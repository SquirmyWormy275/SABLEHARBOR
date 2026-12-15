"""Check the publication compatibility backend's actual PDF output contract."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.company_closeout.publications import normalize_with_pypdf

try:
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
except ImportError:
    PdfReader = None


@unittest.skipIf(
    PdfReader is None, "publication environment needs tools/documents/requirements.txt"
)
class PdfNormalizationTests(unittest.TestCase):
    def test_volatile_metadata_does_not_change_normalized_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            outputs = []
            for index in (1, 2):
                writer = PdfWriter()
                writer.add_blank_page(width=612, height=792)
                page = writer.add_blank_page(width=400, height=600)
                page.rotate(90)
                writer.add_metadata(
                    {"/CreationDate": f"D:2026010{index}120000Z", "/Title": f"volatile-{index}"}
                )
                metadata = DecodedStreamObject()
                metadata.set_data(f"<xmp>volatile-{index}</xmp>".encode())
                metadata[NameObject("/Type")] = NameObject("/Metadata")
                metadata[NameObject("/Subtype")] = NameObject("/XML")
                writer._root_object[NameObject("/Metadata")] = writer._add_object(metadata)
                writer.generate_file_identifiers()
                source = tmp / f"source-{index}.pdf"
                writer.write(source)
                output = tmp / f"output-{index}.pdf"
                normalize_with_pypdf(source, output)
                outputs.append(output.read_bytes())
                reader = PdfReader(output)
                self.assertIsNone(reader.metadata)
                self.assertNotIn("/Metadata", reader.trailer["/Root"])
                self.assertEqual(len(reader.pages), 2)
                self.assertEqual(tuple(reader.pages[0].mediabox), (0, 0, 612, 792))
                self.assertEqual(tuple(reader.pages[1].mediabox), (0, 0, 400, 600))
                self.assertEqual(reader.pages[1].rotation, 90)
                self.assertEqual(len(reader.trailer["/ID"]), 2)
                self.assertEqual(len(reader.trailer["/ID"][0].original_bytes), 16)
                self.assertEqual(reader.trailer["/ID"][0], reader.trailer["/ID"][1])
            self.assertEqual(outputs[0], outputs[1])

    def test_changed_page_has_different_identifier(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            identifiers = []
            for width in (300, 600):
                writer = PdfWriter()
                writer.add_blank_page(width=width, height=792)
                writer.write(tmp / "source.pdf")
                normalize_with_pypdf(tmp / "source.pdf", tmp / "output.pdf")
                identifiers.append(PdfReader(tmp / "output.pdf").trailer["/ID"][0])
            self.assertNotEqual(identifiers[0], identifiers[1])

    def test_encrypted_input_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            writer = PdfWriter()
            writer.add_blank_page(width=612, height=792)
            writer.encrypt("publication-test-password")
            writer.write(tmp / "encrypted.pdf")
            with self.assertRaises(ValueError):
                normalize_with_pypdf(tmp / "encrypted.pdf", tmp / "output.pdf")
            self.assertFalse((tmp / "output.pdf").exists())

    def test_changed_text_is_preserved_and_changes_identifier(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            identifiers = []
            for text in ("first publication", "revised publication"):
                writer = PdfWriter()
                writer.pdf_header = "%PDF-1.7"
                page = writer.add_blank_page(width=612, height=792)
                page[NameObject("/Resources")] = DictionaryObject(
                    {
                        NameObject("/Font"): DictionaryObject(
                            {
                                NameObject("/F1"): DictionaryObject(
                                    {
                                        NameObject("/Type"): NameObject("/Font"),
                                        NameObject("/Subtype"): NameObject("/Type1"),
                                        NameObject("/BaseFont"): NameObject("/Helvetica"),
                                    }
                                ),
                            }
                        ),
                    }
                )
                content = DecodedStreamObject()
                content.set_data(f"BT /F1 12 Tf 40 700 Td ({text}) Tj ET".encode())
                page.replace_contents(content)
                writer.write(tmp / "source.pdf")
                normalize_with_pypdf(tmp / "source.pdf", tmp / "output.pdf")
                reader = PdfReader(tmp / "output.pdf")
                self.assertEqual(reader.pdf_header, "%PDF-1.7")
                self.assertEqual(reader.pages[0].extract_text(), text)
                self.assertEqual(tuple(reader.pages[0].mediabox), (0, 0, 612, 792))
                self.assertEqual(reader.trailer["/ID"][0], reader.trailer["/ID"][1])
                identifiers.append(reader.trailer["/ID"][0])
            self.assertNotEqual(identifiers[0], identifiers[1])
