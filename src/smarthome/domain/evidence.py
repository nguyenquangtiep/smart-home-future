"""Protocol-independent evidence provenance and dispatch boundary notification."""

from enum import StrEnum


class EvidenceQuality(StrEnum):
    REPORTED = "reported"
    ASSUMED = "assumed"
    UNTRUSTED = "untrusted"
    SIMULATED = "simulated"
