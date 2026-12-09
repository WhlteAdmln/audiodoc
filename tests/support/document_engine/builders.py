# Copyright (c) 2026 Nikolai Zelensky
"""Small valid document and image factories for document engine tests.

All functions return bytes so callers can create files
in an isolated pytest temporary directory (tmp_path).
"""

import csv
from importlib import import_module
from io import BytesIO, StringIO
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from tests.support.document_engine.archive_rewrites import replace_member


def create_txt() -> bytes:
    """Create a small plain-text document."""
    return b"TXT test\nDocument engine works!\n"


def create_md() -> bytes:
    """Create a small Markdown document."""
    return b"# Markdown test\n\nDocument engine **works**!\n"


def create_html() -> bytes:
    """Create a small HTML document."""
    return (
        b"<!doctype html>"
        b'<html lang="en"><head><meta charset="utf-8">'
        b"<title>HTML test</title></head>"
        b"<body><h1>HTML test</h1>"
        b"<p>Document engine works!</p></body></html>"
    )


def create_xml() -> bytes:
    """Create a small XML document."""
    return (
        b'<?xml version="1.0" encoding="utf-8"?>'
        b"<document><title>XML test</title>"
        b"<body>Document engine works!</body></document>"
    )


def create_csv() -> bytes:
    """Create a small CSV document."""
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerows(
        (
            ("Name", "Value"),
            ("Document engine", "Works!"),
        ),
    )
    return output.getvalue().encode("utf-8")


def create_rtf() -> bytes:
    """Create a small Rich Text Format document."""
    return (
        rb"{\rtf1\ansi\deff0"
        rb"{\fonttbl{\f0 Arial;}}"
        rb"\f0\fs24 RTF test\par "
        rb"Document engine works!\par}"
    )


def create_docx() -> bytes:
    """Create a small DOCX document."""
    docx = import_module("docx")
    document = docx.Document()
    document.add_heading("DOCX test", level=1)
    document.add_paragraph("Document engine works!")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Name"
    table.cell(0, 1).text = "Value"

    output = BytesIO()
    document.save(output)
    return output.getvalue()


def create_xlsx() -> bytes:
    """Create a small XLSX workbook."""
    openpyxl = import_module("openpyxl")
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Test sheet"
    sheet.append(["Name", "Value"])
    sheet.append(["Document engine", "Works!"])

    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def create_pptx() -> bytes:
    """Create a small PPTX presentation."""
    pptx = import_module("pptx")
    presentation = pptx.Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide.shapes.title.text = "PPTX test"
    slide.placeholders[1].text = "Document engine works!"

    output = BytesIO()
    presentation.save(output)
    return output.getvalue()


def create_long_pptx(slide_count: int) -> bytes:
    """Create a PPTX presentation with one titled slide per number."""
    pptx = import_module("pptx")
    presentation = pptx.Presentation()
    for number in range(1, slide_count + 1):
        slide = presentation.slides.add_slide(presentation.slide_layouts[5])
        slide.shapes.title.text = f"Slide {number}"

    output = BytesIO()
    presentation.save(output)
    return output.getvalue()


def create_docx_with_embedded_workbook() -> bytes:
    """Create a DOCX document that carries a workbook like a native chart."""
    output = BytesIO(create_docx())
    with ZipFile(output, "a", compression=ZIP_DEFLATED) as archive:
        archive.writestr(
            "word/embeddings/Microsoft_Excel_Worksheet.xlsx",
            create_xlsx(),
        )
    return output.getvalue()


def create_epub() -> bytes:
    """Create a small EPUB book."""
    epub = import_module("ebooklib.epub")
    book = epub.EpubBook()
    book.set_identifier("test-document")
    book.set_title("EPUB test")
    book.set_language("en")

    chapter = epub.EpubHtml(
        title="Chapter 1",
        file_name="chapter1.xhtml",
        lang="en",
    )
    chapter.content = "<h1>EPUB test</h1><p>Document engine works!</p>"
    book.add_item(chapter)
    book.spine = ["nav", chapter]
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())

    buffer = BytesIO()
    epub.write_epub(buffer, book)
    return buffer.getvalue()


def create_epub_with_navigation(
    file_name: str, heading: str, chapter_text: str
) -> bytes:
    """Create an EPUB whose navigation document has a heading outside its nav."""
    epub = import_module("ebooklib.epub")
    book = epub.EpubBook()
    book.set_identifier("navigation-document")
    book.set_title("Navigation test")
    book.set_language("en")

    navigation = epub.EpubHtml(title="Contents", file_name=file_name, lang="en")
    navigation.content = (
        f"<h1>{heading}</h1>"
        '<nav epub:type="toc"><ol><li><a href="part1.xhtml">Part 1</a></li></ol></nav>'
    )
    navigation.properties = ["nav"]
    chapter = epub.EpubHtml(title="Part 1", file_name="part1.xhtml", lang="en")
    chapter.content = f"<p>{chapter_text}</p>"
    book.add_item(navigation)
    book.add_item(chapter)
    book.spine = [navigation, chapter]

    buffer = BytesIO()
    epub.write_epub(buffer, book)
    return buffer.getvalue()


def create_epub_chapters(
    chapters: tuple[tuple[str, str], ...], spine: tuple[str, ...]
) -> bytes:
    """Create an EPUB with chapters in manifest order and a separate spine.

    Each chapter is a file name and its paragraph; the spine lists file names.
    """
    epub = import_module("ebooklib.epub")
    book = epub.EpubBook()
    book.set_identifier("spine-order")
    book.set_title("Spine order")
    book.set_language("en")
    items = {}
    for file_name, text in chapters:
        chapter = epub.EpubHtml(title=file_name, file_name=file_name, lang="en")
        chapter.content = f"<p>{text}</p>"
        book.add_item(chapter)
        items[file_name] = chapter
    book.spine = [items[file_name] for file_name in spine]
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    buffer = BytesIO()
    epub.write_epub(buffer, book)
    return buffer.getvalue()


def create_fb2() -> bytes:
    """Create a small FictionBook 2 document."""
    return (
        b'<?xml version="1.0" encoding="utf-8"?>'
        b'<FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/2.0">'
        b"<description><title-info><book-title>FB2 test</book-title>"
        b"</title-info></description>"
        b"<body><section><title><p>FB2 test</p></title>"
        b"<p>Document engine works!</p>"
        b"<p>Text <emphasis>with emphasis</emphasis> preserved.</p>"
        b"</section></body></FictionBook>"
    )


def create_pdf() -> bytes:
    """Create a small text-based PDF document."""
    pymupdf = import_module("pymupdf")

    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "PDF document test")
    data = document.tobytes()
    document.close()
    return data


def create_image_only_pdf() -> bytes:
    """Create a PDF containing an image without a text layer."""
    pymupdf = import_module("pymupdf")
    document = pymupdf.open()
    page = document.new_page()
    page.insert_image(page.rect, stream=create_ocr_image())
    data = document.tobytes()
    document.close()
    return data


def create_odt() -> bytes:
    """Create a small ODT document."""
    odf_opendocument = import_module("odf.opendocument")
    odf_text = import_module("odf.text")

    document = odf_opendocument.OpenDocumentText()
    document.text.addElement(odf_text.H(outlinelevel=1, text="ODT test"))
    document.text.addElement(odf_text.P(text="Document engine works!"))
    output = BytesIO()
    document.save(output)
    return output.getvalue()


ODF_HEADING = "h"
ODF_LIST_ITEM = "li"


def create_odt_blocks(blocks: tuple[tuple[str, str], ...]) -> bytes:
    """Create an ODT document of headings, paragraphs and list items in order.

    Each block is a kind, ``h``, ``p`` or ``li``, and its text.
    """
    odf_opendocument = import_module("odf.opendocument")
    odf_text = import_module("odf.text")
    document = odf_opendocument.OpenDocumentText()
    for kind, text in blocks:
        paragraph = (
            odf_text.H(outlinelevel=1, text=text)
            if kind == ODF_HEADING
            else odf_text.P(text=text)
        )
        if kind == ODF_LIST_ITEM:
            item = odf_text.ListItem()
            item.addElement(paragraph)
            paragraph = odf_text.List()
            paragraph.addElement(item)
        document.text.addElement(paragraph)
    output = BytesIO()
    document.save(output)
    return output.getvalue()


WORD_NAMESPACE = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DOCUMENT_RELATIONSHIPS = "word/_rels/document.xml.rels"
CONTENT_TYPES = "[Content_Types].xml"
STYLES_PART = "word/styles.xml"


def docx_numbered(text: str, level: int, number: str = "1") -> str:
    """Return the XML of a DOCX paragraph numbered by a list at a level."""
    return (
        f'<w:p><w:pPr><w:numPr><w:ilvl w:val="{level}"/><w:numId w:val="{number}"/>'
        f"</w:numPr></w:pPr><w:r><w:t>{escape(text)}</w:t></w:r></w:p>"
    )


def docx_outlined(text: str, outline: int) -> str:
    """Return the XML of a DOCX paragraph with a direct outline level."""
    return (
        f'<w:p><w:pPr><w:outlineLvl w:val="{outline}"/></w:pPr>'
        f"<w:r><w:t>{escape(text)}</w:t></w:r></w:p>"
    )


def create_docx_body(paragraphs: tuple[str, ...], formats: tuple[str, ...]) -> bytes:
    """Create a DOCX document of paragraph XML numbered by one multilevel list.

    The list has the number ``1`` and a level for each number format in order;
    without formats the document has no numbering part.
    """
    if not formats:
        return _docx_without_numbering(paragraphs, "")
    levels = "".join(
        f'<w:lvl w:ilvl="{level}"><w:numFmt w:val="{form}"/></w:lvl>'
        for level, form in enumerate(formats)
    )
    numbering = (
        f'<w:abstractNum w:abstractNumId="3">{levels}</w:abstractNum>'
        '<w:num w:numId="1"><w:abstractNumId w:val="3"/></w:num>'
    )
    return create_docx_numbering(paragraphs, numbering)


def create_docx_numbering(
    paragraphs: tuple[str, ...], numbering: str, styles: str = ""
) -> bytes:
    """Create a DOCX document of paragraph XML with the XML of its numbering part.

    The numbering is the content of ``w:numbering``, and the styles are added to
    the styles of the python-docx template.
    """
    numbering_part = (
        f'<w:numbering xmlns:w="{WORD_NAMESPACE}">{numbering}</w:numbering>'
    )
    return _with_numbering(
        _docx_without_numbering(paragraphs, styles), numbering_part.encode()
    )


def _docx_without_numbering(paragraphs: tuple[str, ...], styles: str) -> bytes:
    """Create a DOCX document of paragraph XML and extra styles without numbering."""
    docx = import_module("docx")
    document = docx.Document()
    part = document.part
    for key, relationship in list(part.rels.items()):
        if relationship.reltype.endswith("/numbering"):
            part.drop_rel(key)
    output = BytesIO()
    document.save(output)
    body = (
        f'<w:document xmlns:w="{WORD_NAMESPACE}"><w:body>'
        f"{''.join(paragraphs)}</w:body></w:document>"
    )
    data = replace_member(output.getvalue(), "word/document.xml", body.encode())
    with ZipFile(BytesIO(data)) as archive:
        style_part = archive.read(STYLES_PART)
    return replace_member(
        data,
        STYLES_PART,
        style_part.replace(b"</w:styles>", f"{styles}</w:styles>".encode()),
    )


def _with_numbering(data: bytes, numbering: bytes) -> bytes:
    """Return a DOCX package with a numbering part related to its document."""
    relationship = (
        '<Relationship Id="rIdNumbering" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/numbering" Target="numbering.xml"/>'
    )
    content_type = (
        '<Override PartName="/word/numbering.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>'
    )
    output = BytesIO()
    with ZipFile(BytesIO(data)) as source, ZipFile(output, "w") as target:
        for item in source.infolist():
            member = source.read(item)
            if item.filename == DOCUMENT_RELATIONSHIPS:
                member = member.replace(
                    b"</Relationships>", f"{relationship}</Relationships>".encode()
                )
            elif item.filename == CONTENT_TYPES:
                member = member.replace(b"</Types>", f"{content_type}</Types>".encode())
            target.writestr(item, member)
        target.writestr("word/numbering.xml", numbering)
    return output.getvalue()


ODF_CONTENT_NAMESPACES = (
    'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
    'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
    'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
)


def create_odt_content(body: str, styles: str = "") -> bytes:
    """Create an ODT document from the XML of its text body and automatic styles."""
    content = (
        f"<office:document-content {ODF_CONTENT_NAMESPACES}>"
        f"<office:automatic-styles>{styles}</office:automatic-styles>"
        f"<office:body><office:text>{body}</office:text></office:body>"
        "</office:document-content>"
    )
    return replace_member(create_odt(), "content.xml", content.encode())


_ODS_ROWS = (("Name", "Value"), ("Document engine", "Works!"))


def create_ods(rows: tuple[tuple[str, ...], ...] = _ODS_ROWS) -> bytes:
    """Create a small ODS spreadsheet with one sheet of the given rows."""
    odf_opendocument = import_module("odf.opendocument")
    odf_table = import_module("odf.table")
    odf_text = import_module("odf.text")

    document = odf_opendocument.OpenDocumentSpreadsheet()
    table = odf_table.Table(name="Test sheet")
    for values in rows:
        row = odf_table.TableRow()
        for value in values:
            cell = odf_table.TableCell()
            cell.addElement(odf_text.P(text=value))
            row.addElement(cell)
        table.addElement(row)
    document.spreadsheet.addElement(table)

    output = BytesIO()
    document.save(output)
    return output.getvalue()


def create_repeated_ods(
    rows: tuple[tuple[int, tuple[tuple[str, int], ...]], ...],
) -> bytes:
    """Create an ODS sheet whose rows and cells carry LibreOffice repeat counts.

    Each row is its repeat count and its cells; each cell is its text and repeat
    count, and an empty text makes an empty cell.
    """
    odf_opendocument = import_module("odf.opendocument")
    odf_table = import_module("odf.table")
    odf_text = import_module("odf.text")
    document = odf_opendocument.OpenDocumentSpreadsheet()
    table = odf_table.Table(name="Test sheet")
    for row_count, cells in rows:
        row = odf_table.TableRow(numberrowsrepeated=row_count)
        for value, cell_count in cells:
            cell = odf_table.TableCell(numbercolumnsrepeated=cell_count)
            if value:
                cell.addElement(odf_text.P(text=value))
            row.addElement(cell)
        table.addElement(row)
    document.spreadsheet.addElement(table)
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def create_merged_ods(
    rows: tuple[tuple[tuple[str, int, bool], ...], ...],
) -> bytes:
    """Create an ODS sheet whose merged cells cover the cells after them.

    Each cell is its text, its count and whether it is covered: a covered cell
    repeats by its count, and any other cell spans that many columns.
    """
    odf_opendocument = import_module("odf.opendocument")
    odf_table = import_module("odf.table")
    odf_text = import_module("odf.text")
    document = odf_opendocument.OpenDocumentSpreadsheet()
    table = odf_table.Table(name="Test sheet")
    for cells in rows:
        row = odf_table.TableRow()
        for value, count, covered in cells:
            cell = (
                odf_table.CoveredTableCell(numbercolumnsrepeated=count)
                if covered
                else odf_table.TableCell(numbercolumnsspanned=count)
            )
            if value:
                cell.addElement(odf_text.P(text=value))
            row.addElement(cell)
        table.addElement(row)
    document.spreadsheet.addElement(table)
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def create_odp() -> bytes:
    """Create a small ODP presentation."""
    odf_draw = import_module("odf.draw")
    odf_opendocument = import_module("odf.opendocument")
    odf_style = import_module("odf.style")
    odf_text = import_module("odf.text")

    document = odf_opendocument.OpenDocumentPresentation()
    frame_style = odf_style.Style(name="FrameStyle", family="graphic")
    document.automaticstyles.addElement(frame_style)

    page = odf_draw.Page(name="Slide 1", masterpagename="Default")
    frame = odf_draw.Frame(
        stylename=frame_style,
        width="15cm",
        height="5cm",
        x="1cm",
        y="1cm",
    )
    textbox = odf_draw.TextBox()
    textbox.addElement(odf_text.P(text="ODP test"))
    textbox.addElement(odf_text.P(text="Document engine works!"))
    frame.addElement(textbox)
    page.addElement(frame)
    document.presentation.addElement(page)

    output = BytesIO()
    document.save(output)
    return output.getvalue()


def create_odp_blocks(blocks: tuple[tuple[str, str], ...]) -> bytes:
    """Create an ODP slide whose text box holds headings and paragraphs in order.

    Each block is a kind, ``h`` or ``p``, and its text.
    """
    odf_draw = import_module("odf.draw")
    odf_opendocument = import_module("odf.opendocument")
    odf_text = import_module("odf.text")
    document = odf_opendocument.OpenDocumentPresentation()
    textbox = odf_draw.TextBox()
    for kind, text in blocks:
        textbox.addElement(
            odf_text.H(outlinelevel=1, text=text)
            if kind == ODF_HEADING
            else odf_text.P(text=text),
            check_grammar=False,
        )
    frame = odf_draw.Frame(width="15cm", height="5cm", x="1cm", y="1cm")
    frame.addElement(textbox)
    page = odf_draw.Page(name="Slide 1", masterpagename="Default")
    page.addElement(frame)
    document.presentation.addElement(page)
    output = BytesIO()
    document.save(output)
    return output.getvalue()


ODP_CONTENT_NAMESPACES = (
    f"{ODF_CONTENT_NAMESPACES} "
    'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
    'xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:presentation:1.0"'
)


def create_odp_content(pages: str, styles: str = "") -> bytes:
    """Create an ODP presentation from the XML of its pages and automatic styles."""
    content = (
        f"<office:document-content {ODP_CONTENT_NAMESPACES}>"
        f"<office:automatic-styles>{styles}</office:automatic-styles>"
        "<office:body><office:presentation>"
        f"{pages}</office:presentation></office:body></office:document-content>"
    )
    return replace_member(create_odp(), "content.xml", content.encode())


def create_scanned_pdf() -> bytes:
    """Create a PDF with a text page and a scanned image page."""
    pymupdf = import_module("pymupdf")
    image_module = import_module("PIL.Image")
    image_draw_module = import_module("PIL.ImageDraw")
    image_font_module = import_module("PIL.ImageFont")

    image = image_module.new("RGB", (1200, 400), "white")
    draw = image_draw_module.Draw(image)
    try:
        font = image_font_module.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            48,
        )
    except OSError:
        font = image_font_module.load_default()
    draw.text((50, 70), "Scanned PDF OCR Test", fill="black", font=font)
    draw.text(
        (50, 170),
        "This page has no text layer.",
        fill="black",
        font=font,
    )

    image_data = BytesIO()
    image.save(image_data, format="PNG")

    document = pymupdf.open()
    text_page = document.new_page()
    text_page.insert_text(
        (72, 100),
        "This is a normal PDF text page.",
        fontsize=18,
    )
    image_page = document.new_page()
    image_page.insert_image(image_page.rect, stream=image_data.getvalue())
    data = document.tobytes()
    document.close()
    image.close()
    return data


def create_ocr_image() -> bytes:
    """Create a small PNG image containing text for OCR tests."""
    image_module = import_module("PIL.Image")
    image_draw_module = import_module("PIL.ImageDraw")
    image_font_module = import_module("PIL.ImageFont")

    image = image_module.new("RGB", (1200, 400), "white")
    draw = image_draw_module.Draw(image)
    try:
        font = image_font_module.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            48,
        )
    except OSError:
        font = image_font_module.load_default(size=48)
    draw.text((50, 70), "Document Engine OCR Test", fill="black", font=font)
    draw.text((50, 170), "Hello! This is a test.", fill="black", font=font)
    output = BytesIO()
    image.save(output, format="PNG")
    image.close()
    return output.getvalue()


def create_djvu() -> bytes:
    """Create a minimal DJVU signature payload for mocked DjVuLibre tests."""
    return b"AT&TFORM\x00\x00\x00\x04DJVU"
