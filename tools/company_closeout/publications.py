"""Dated company publication successor using the preserved approved renderer.

The predecessor module's exact bytes are pinned by immutable finance evidence.
This entry point extends the document population and supplies the reproducible
pypdf 7 normalizer used for current builds.
"""

import hashlib
import tempfile
from pathlib import Path

from tools.documents import build_controlled_publications as predecessor

COMPANY_DOCS = [
    ("docs/canon/ENTERPRISE_APPOINTMENTS_2026-09-13.md", "docs/governance/publications/SH-ENTERPRISE-PPL-20260913_v1.0.0.pdf", "corporate"),
    ("docs/governance/ENTERPRISE_COORDINATION_2026-09-13.md", "docs/governance/publications/SH-ENTERPRISE-COORD-20260913_v1.0.0.pdf", "corporate"),
    ("docs/internal/company-closeout/INSPECTION_GUIDE_v1.2.0.md", "docs/finance/publications/SH-COMPANY-INSPECTION-20260922_v1.2.0.pdf", "corporate"),
    ("docs/canon/J2_PERSONNEL_COMPLETION_2026-09-22.md", "docs/governance/publications/SH-J2-PERSONNEL-20260922_v1.0.0.pdf", "corporate"),
    ("docs/canon/ARU_ADMINISTRATIVE_COMPLETION_2026-09-22.md", "docs/legal/publications/SH-ARU-ADMIN-20260922_v1.0.0.pdf", "corporate"),
    ("docs/canon/ADVISORY_LEGAL_IMPLEMENTATION_2026-09-22.md", "docs/legal/publications/SH-ADVISORY-LEGAL-20260922_v1.0.0.pdf", "corporate"),
    ("docs/j2/alexandria/COMPANY_INFORMATION_POLICY_IMPLEMENTATION_2026-09-22.md", "docs/governance/publications/SH-INFORMATION-POLICY-20260922_v1.0.0.pdf", "corporate"),
    ("docs/internal/company-closeout/INSPECTION_GUIDE_v1.1.0.md", "docs/finance/publications/SH-COMPANY-INSPECTION-20260922_v1.1.0.pdf", "corporate"),
    ("docs/canon/ARU_SECURED_FINANCING_SUCCESSOR_2026-09-22.md", "docs/finance/publications/SH-ARU-SECURED-20260922_v1.0.0.pdf", "corporate"),
    ("docs/canon/CAPITAL_DESIGNATION_RIGHTS_2026-09-22.md", "docs/governance/publications/SH-CAP-RIGHTS-20260922_v1.0.0.pdf", "corporate"),
    ("docs/canon/CRADLE_HOST_TERMS_2026-09-22.md", "docs/legal/host-successor/publications/SH-HOST-B-ADOPTION-20260922_v1.0.0.pdf", "corporate"),
    ("docs/legal/host-successor/KGM_B_2026-09-22.md", "docs/legal/host-successor/publications/SH-HOST-KGM-B-20260922_v1.0.0.pdf", "corporate"),
    ("docs/legal/host-successor/DEMOTTE_B_2026-09-22.md", "docs/legal/host-successor/publications/SH-HOST-DEMOTTE-B-20260922_v1.0.0.pdf", "corporate"),
    ("docs/canon/COMPANY_CLOSEOUT_DIRECTIONS_2026-09-15.md", "docs/governance/publications/SH-COMPANY-DIRECTIONS-20260915_v1.2.0.pdf", "corporate"),
    ("docs/internal/company-closeout/INSPECTION_GUIDE.md", "docs/finance/publications/SH-COMPANY-INSPECTION-20260915_v1.0.0.pdf", "corporate"),
    ("docs/finance/evidence/company-closeout/SOVEREIGNTY_METHOD.md", "docs/finance/publications/SH-COMPANY-SOVEREIGNTY-20260915_v1.0.0.pdf", "corporate"),
    ("docs/finance/evidence/company-closeout/ADOPTED_PARENT_TAX.md", "docs/finance/publications/SH-COMPANY-PARENT-TAX-20260915_v2.0.0.pdf", "corporate"),
]


def normalize_with_pypdf(source: Path, destination: Path) -> None:
    """Retain the pages of a generated publication and derive its ID from their bytes."""
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import ArrayObject, ByteStringObject, NameObject

    reader = PdfReader(source, strict=True)
    if reader.is_encrypted or reader.get_fields():
        raise ValueError("normalization supports only unencrypted, non-interactive publications")
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page, excluded_keys=("/Metadata",))
    writer.metadata = None

    # pypdf 7 generates random IDs. Hash the ID-free serialization before adding
    # the two matching 16-byte identifiers prescribed for a new document.
    with tempfile.TemporaryFile() as content:
        writer.write(content)
        content.seek(0)
        identifier = ByteStringObject(hashlib.file_digest(content, "sha256").digest()[:16])
        content.seek(0)
        normalized = PdfReader(content, strict=True)
        normalized.trailer[NameObject("/ID")] = ArrayObject((identifier, identifier))
        # This public cloning API copies /ID in both pypdf 7.0 and 7.3; the
        # writer's private identifier attribute changed between those versions.
        final_writer = PdfWriter()
        final_writer.clone_document_from_reader(normalized)
        final_writer.pdf_header = normalized.pdf_header
        final_writer.write(destination)


def main():
    previous = predecessor.DOCS
    previous_normalizer = predecessor.normalize_with_pypdf
    try:
        predecessor.DOCS = [*previous, *COMPANY_DOCS]
        predecessor.normalize_with_pypdf = normalize_with_pypdf
        predecessor.main()
    finally:
        predecessor.DOCS = previous
        predecessor.normalize_with_pypdf = previous_normalizer


if __name__ == "__main__":
    main()
