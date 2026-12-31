"""Regression check for text-based browser PDFs of the fictional patta.

Run python tests/check_buy_print.py english.pdf [tamil.pdf] after printing
the screened 1,500 sq ft residential Simmakkal sample at 100% on A4.
"""
import sys

import fitz


def check_pdf(path, tamil=False):
    with fitz.open(path) as report:
        assert len(report) == 1, f"Expected one sheet, got {len(report)}"
        page = report[0]
        assert abs(page.rect.width - 595) < 2 and abs(page.rect.height - 842) < 2
        text = " ".join(page.get_text().split())
        if tamil:
            # Tamil glyph extraction varies by font. Inspect the layout visually too.
            assert "Tamil translation not yet reviewed" in text
        else:
            assert "Tamil translation not yet reviewed" not in text
            for warning in (
                "Synthetic estimates", "Unverified rules", "not a sale price",
                "Rates unverified", "Preliminary check, not an approval",
                "Later amendments are not included", "Unverified limit",
                "Still unknown", "Matching guideline value",
                "Ownership, legal title and current approvals",
            ):
                assert warning in text, warning
        assert text.count("Matched") == 5
        assert "not checked against any registry" in text
        assert "does not verify legal title or document authenticity" in text


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    check_pdf(sys.argv[1])
    if len(sys.argv) == 3:
        check_pdf(sys.argv[2], tamil=True)
    print("Buy Check A4 print regression passed.")
