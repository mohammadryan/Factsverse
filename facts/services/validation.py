"""Fact verification, authoritative source validation, and duplicate detection."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

from django.utils import timezone

from facts.models import Fact, Source, normalize_fact_fingerprint


TRUSTED_DOMAINS: dict[str, tuple[str, str]] = {
    "nasa.gov": ("NASA", Source.AuthorityTier.TIER_1_PRIMARY),
    "science.nasa.gov": ("NASA Science", Source.AuthorityTier.TIER_1_PRIMARY),
    "apod.nasa.gov": ("NASA APOD", Source.AuthorityTier.TIER_1_PRIMARY),
    "eonet.gsfc.nasa.gov": ("NASA EONET", Source.AuthorityTier.TIER_1_PRIMARY),
    "esa.int": ("European Space Agency", Source.AuthorityTier.TIER_1_PRIMARY),
    "noaa.gov": ("NOAA", Source.AuthorityTier.TIER_1_PRIMARY),
    "oceanexplorer.noaa.gov": ("NOAA Ocean Exploration", Source.AuthorityTier.TIER_1_PRIMARY),
    "usgs.gov": ("U.S. Geological Survey", Source.AuthorityTier.TIER_1_PRIMARY),
    "nih.gov": ("National Institutes of Health", Source.AuthorityTier.TIER_1_PRIMARY),
    "pubmed.ncbi.nlm.nih.gov": ("PubMed / NIH", Source.AuthorityTier.TIER_1_PRIMARY),
    "pmc.ncbi.nlm.nih.gov": ("PubMed Central / NIH", Source.AuthorityTier.TIER_1_PRIMARY),
    "cern.ch": ("CERN", Source.AuthorityTier.TIER_1_PRIMARY),
    "home.cern": ("CERN", Source.AuthorityTier.TIER_1_PRIMARY),
    "mbari.org": ("Monterey Bay Aquarium Research Institute", Source.AuthorityTier.TIER_1_PRIMARY),
    "whoi.edu": ("Woods Hole Oceanographic Institution", Source.AuthorityTier.TIER_1_PRIMARY),
    "si.edu": ("Smithsonian Institution", Source.AuthorityTier.TIER_1_PRIMARY),
    "naturalhistory.si.edu": ("Smithsonian National Museum of Natural History", Source.AuthorityTier.TIER_1_PRIMARY),
    "nature.com": ("Nature", Source.AuthorityTier.TIER_2_ENCYCLOPEDIC),
    "science.org": ("Science / AAAS", Source.AuthorityTier.TIER_2_ENCYCLOPEDIC),
    "pnas.org": ("PNAS", Source.AuthorityTier.TIER_2_ENCYCLOPEDIC),
    "royalsociety.org": ("The Royal Society", Source.AuthorityTier.TIER_2_ENCYCLOPEDIC),
    "openalex.org": ("OpenAlex Scientific Index", Source.AuthorityTier.TIER_2_ENCYCLOPEDIC),
    "doi.org": ("DOI Scientific Registry", Source.AuthorityTier.TIER_2_ENCYCLOPEDIC),
    "britannica.com": ("Encyclopaedia Britannica", Source.AuthorityTier.TIER_2_ENCYCLOPEDIC),
    "en.wikipedia.org": ("Wikipedia (Cited Reference)", Source.AuthorityTier.TIER_2_ENCYCLOPEDIC),
    "nationalgeographic.com": ("National Geographic", Source.AuthorityTier.TIER_3_CURATED),
    "smithsonianmag.com": ("Smithsonian Magazine", Source.AuthorityTier.TIER_3_CURATED),
    "earthobservatory.nasa.gov": ("NASA Earth Observatory", Source.AuthorityTier.TIER_1_PRIMARY),
    "amnh.org": ("American Museum of Natural History", Source.AuthorityTier.TIER_3_CURATED),
    "harvard.edu": ("Harvard University", Source.AuthorityTier.TIER_2_ENCYCLOPEDIC),
    "mit.edu": ("MIT", Source.AuthorityTier.TIER_2_ENCYCLOPEDIC),
    "ox.ac.uk": ("University of Oxford", Source.AuthorityTier.TIER_2_ENCYCLOPEDIC),
    "cam.ac.uk": ("University of Cambridge", Source.AuthorityTier.TIER_2_ENCYCLOPEDIC),
    "stanford.edu": ("Stanford University", Source.AuthorityTier.TIER_2_ENCYCLOPEDIC),
    "caltech.edu": ("Caltech", Source.AuthorityTier.TIER_2_ENCYCLOPEDIC),
}

DISALLOWED_UNSUPPORTED_PHRASES = (
    "only 1% of people know",
    "1% of people know",
    "99% of people don't know",
    "doctors hate this",
    "guaranteed miracle",
)


@dataclass
class ValidationResult:
    is_valid: bool
    approval_status: str
    reason: str
    domain: str
    authority_tier: str
    content_hash: str


def extract_domain(url: str) -> str:
    """Return normalized lowercase domain without leading www."""
    parsed = urlparse((url or "").strip())
    host = (parsed.netloc or "").lower().split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    return host


def is_trusted_domain(domain: str) -> tuple[bool, str, str]:
    """Check if domain matches or is a subdomain of a trusted authoritative source."""
    if not domain:
        return False, "", ""
    if domain in TRUSTED_DOMAINS:
        name, tier = TRUSTED_DOMAINS[domain]
        return True, name, tier
    for trusted, meta in TRUSTED_DOMAINS.items():
        if domain.endswith("." + trusted):
            return True, meta[0], meta[1]
    if domain.endswith((".gov", ".edu", ".ac.uk")):
        return True, domain, Source.AuthorityTier.TIER_2_ENCYCLOPEDIC
    return False, "", ""


def _tokenize(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]{4,}", (text or "").lower())
    stop = {"that", "this", "with", "from", "have", "were", "they", "their", "which", "about", "there", "these"}
    return {w for w in words if w not in stop}


def is_near_duplicate(headline: str, fact_text: str, content_hash: str) -> bool:
    """Check exact fingerprint and high-overlap token Jaccard similarity against stored facts."""
    if Fact.objects.filter(content_hash=content_hash).exists():
        return True

    new_tokens = _tokenize(f"{headline} {fact_text}")
    if len(new_tokens) < 4:
        return False

    # Compare against recent and same-length candidates to stay fast in Python
    candidates = Fact.objects.values_list("headline", "fact_text")
    for existing_headline, existing_text in candidates:
        existing_tokens = _tokenize(f"{existing_headline} {existing_text}")
        if not existing_tokens:
            continue
        intersection = len(new_tokens & existing_tokens)
        union = len(new_tokens | existing_tokens)
        if union > 0 and (intersection / union) >= 0.72:
            return True
    return False


def validate_fact_payload(
    *,
    headline: str,
    fact_text: str,
    explanation: str,
    source_url: str,
    certainty_level: str = Fact.CertaintyLevel.ESTABLISHED_FACT,
    allow_pending_on_unlisted_domain: bool = True,
) -> ValidationResult:
    """Validate factual structure, URL integrity, anti-clickbait rules, and source authority."""
    headline_clean = (headline or "").strip()
    fact_clean = (fact_text or "").strip()
    explanation_clean = (explanation or "").strip()
    url_clean = (source_url or "").strip()

    content_hash = normalize_fact_fingerprint(headline_clean, fact_clean)

    if len(headline_clean) < 10 or len(fact_clean) < 25 or len(explanation_clean) < 35:
        return ValidationResult(
            is_valid=False,
            approval_status=Fact.ApprovalStatus.REJECTED,
            reason="Insufficient factual detail or explanation length.",
            domain="",
            authority_tier="",
            content_hash=content_hash,
        )

    combined_lower = f"{headline_clean} {fact_clean} {explanation_clean}".lower()
    for phrase in DISALLOWED_UNSUPPORTED_PHRASES:
        if phrase in combined_lower:
            return ValidationResult(
                is_valid=False,
                approval_status=Fact.ApprovalStatus.REJECTED,
                reason=f"Rejected unsupported statistical/clickbait claim: '{phrase}'.",
                domain="",
                authority_tier="",
                content_hash=content_hash,
            )

    parsed = urlparse(url_clean)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ValidationResult(
            is_valid=False,
            approval_status=Fact.ApprovalStatus.REJECTED,
            reason="Valid HTTP/HTTPS source URL is required.",
            domain="",
            authority_tier="",
            content_hash=content_hash,
        )

    valid_certainties = {c.value for c in Fact.CertaintyLevel}
    if certainty_level not in valid_certainties:
        return ValidationResult(
            is_valid=False,
            approval_status=Fact.ApprovalStatus.REJECTED,
            reason="Invalid certainty classification.",
            domain="",
            authority_tier="",
            content_hash=content_hash,
        )

    domain = extract_domain(url_clean)
    trusted, _, tier = is_trusted_domain(domain)

    if trusted:
        return ValidationResult(
            is_valid=True,
            approval_status=Fact.ApprovalStatus.APPROVED,
            reason="Verified authoritative source domain.",
            domain=domain,
            authority_tier=tier,
            content_hash=content_hash,
        )

    if allow_pending_on_unlisted_domain:
        return ValidationResult(
            is_valid=True,
            approval_status=Fact.ApprovalStatus.PENDING_REVIEW,
            reason="Source domain requires manual admin verification before publication.",
            domain=domain,
            authority_tier=Source.AuthorityTier.TIER_3_CURATED,
            content_hash=content_hash,
        )

    return ValidationResult(
        is_valid=False,
        approval_status=Fact.ApprovalStatus.REJECTED,
        reason="Untrusted or unverified source domain.",
        domain=domain,
        authority_tier="",
        content_hash=content_hash,
    )


def resolve_or_create_source(source_name: str, source_url: str, authority_tier: str) -> Source:
    """Resolve an existing verified Source record or create one for a valid domain."""
    domain = extract_domain(source_url) or "unknown"
    trusted, canonical_name, canonical_tier = is_trusted_domain(domain)
    final_name = (source_name or canonical_name or domain).strip()[:140]
    final_tier = canonical_tier or authority_tier or Source.AuthorityTier.TIER_3_CURATED
    parsed = urlparse(source_url)
    base_url = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else source_url

    source = Source.objects.filter(domain=domain).first()
    if source:
        return source

    slug_base = re.sub(r"[^a-z0-9-]+", "-", domain.lower()).strip("-") or "source"
    slug = slug_base
    counter = 1
    while Source.objects.filter(slug=slug).exists():
        slug = f"{slug_base}-{counter}"
        counter += 1

    return Source.objects.create(
        name=final_name,
        slug=slug,
        domain=domain,
        base_url=base_url,
        authority_tier=final_tier,
        is_verified_provider=trusted,
    )


def persist_verified_fact(
    *,
    category,
    headline: str,
    fact_text: str,
    explanation: str,
    source_name: str,
    source_url: str,
    secondary_sources: list | None = None,
    tags: list | None = None,
    image_url: str = "",
    visual_theme: str = "cosmic-grid",
    certainty_level: str = Fact.CertaintyLevel.ESTABLISHED_FACT,
    obscurity_score: int = 80,
    is_featured: bool = False,
    is_daily_pick: bool = False,
    is_live_fetched: bool = False,
    force_approved: bool = False,
) -> tuple[Fact | None, str]:
    """
    Validate, deduplicate, and store a fact.
    Returns (Fact or None, outcome_code) where outcome_code is one of:
    'approved', 'pending_review', 'duplicate', 'rejected'.
    """
    validation = validate_fact_payload(
        headline=headline,
        fact_text=fact_text,
        explanation=explanation,
        source_url=source_url,
        certainty_level=certainty_level,
    )
    if not validation.is_valid:
        return None, "rejected"

    if is_near_duplicate(headline, fact_text, validation.content_hash):
        return None, "duplicate"

    approval_status = (
        Fact.ApprovalStatus.APPROVED if force_approved else validation.approval_status
    )
    source_obj = resolve_or_create_source(source_name, source_url, validation.authority_tier)

    fact = Fact.objects.create(
        headline=headline.strip(),
        fact_text=fact_text.strip(),
        explanation=explanation.strip(),
        category=category,
        source=source_obj,
        source_name=source_name.strip(),
        source_url=source_url.strip(),
        secondary_sources=secondary_sources or [],
        tags=tags or [],
        image_url=image_url.strip(),
        visual_theme=visual_theme,
        certainty_level=certainty_level,
        approval_status=approval_status,
        obscurity_score=max(1, min(100, int(obscurity_score))),
        is_featured=is_featured,
        is_daily_pick=is_daily_pick,
        daily_pick_date=timezone.localdate() if is_daily_pick else None,
        is_live_fetched=is_live_fetched,
        content_hash=validation.content_hash,
        last_verified_at=timezone.now(),
    )
    return fact, approval_status
