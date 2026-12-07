"""Write editable paragraphs and tables directly into an Office Open XML document."""
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

from fastcapture.documents.document import png
from fastcapture.documents.pdf_document import output_file

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
PIC = "http://schemas.openxmlformats.org/drawingml/2006/picture"
for prefix, uri in (("w",W),("r",R),("a",A),("wp",WP),("pic",PIC)):
    ET.register_namespace(prefix, uri)


def child(parent, namespace, tag, **attrs):
    return ET.SubElement(parent, f"{{{namespace}}}{tag}", attrs)


def paragraph(parent, text):
    run = child(child(parent, W, "p"), W, "r")
    elem = child(run, W, "t")
    elem.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    elem.text = re.sub(r"[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", text)
    return run


def preview_text(text):
    # Only consecutive aligned rows become table candidates. The user can correct them before saving.
    lines = text.strip("\r\n").splitlines()
    result, rows, columns = [], [], []
    def flush():
        result.extend("\t".join(c.strip() for c in cells) if len(rows) >= 2 else raw.strip()
                      for raw, cells in rows)
        rows.clear()
    for line in lines:
        cells = re.split(r" {2,}|\t+", line.strip())
        starts = [m.end() for m in re.finditer(r" {2,}|\t+", line.strip())]
        if len(cells) < 2:
            flush()
            result.append(line.strip())
        else:
            if len(columns) != len(starts) or any(abs(a-b)>3 for a,b in zip(columns, starts)):
                flush()
            rows.append((line, cells))
            columns = starts
    flush()
    return "\n".join(result)


def write_blocks(body, text):
    table = None
    columns = 0
    for line in text.splitlines():
        cells = line.split("\t")
        if len(cells) == 1:
            paragraph(body, line)
            table = None
            continue
        if table is None or len(cells) != columns:
            columns = len(cells)
            table = child(body, W, "tbl")
            props = child(table, W, "tblPr")
            borders = child(props, W, "tblBorders")
            for side in ("top","left","bottom","right","insideH","insideV"):
                child(borders,W,side, **{f"{{{W}}}val":"single", f"{{{W}}}sz":"4"})
            grid = child(table, W, "tblGrid")
            for _ in cells:
                child(grid,W,"gridCol", **{f"{{{W}}}w":str(9360//columns)})
        row = child(table, W, "tr")
        for value in cells:
            paragraph(child(row, W, "tc"), value)


def picture(body, image, number):
    scale = min(5_943_600/image.width(), 8_229_600/image.height())
    size = {"cx":str(round(image.width()*scale)), "cy":str(round(image.height()*scale))}
    inline = child(child(paragraph(body, ""), W, "drawing"), WP, "inline")
    child(inline, WP, "extent", **size)
    child(inline, WP, "docPr", id=str(number), name=f"页面 {number}")
    data = child(child(inline, A, "graphic"), A, "graphicData", uri=PIC)
    pic = child(data, PIC, "pic")
    nv = child(pic, PIC, "nvPicPr")
    child(nv, PIC, "cNvPr", id="0", name=f"page-{number}.png")
    child(nv, PIC, "cNvPicPr")
    fill = child(pic, PIC, "blipFill")
    child(fill, A, "blip", **{f"{{{R}}}embed":f"img{number}"})
    child(child(fill, A, "stretch"), A, "fillRect")
    props = child(pic, PIC, "spPr")
    transform = child(props, A, "xfrm")
    child(transform, A, "off", x="0", y="0")
    child(transform, A, "ext", **size)
    child(child(props, A, "prstGeom", prst="rect"), A, "avLst")


def write_docx(path, pages):
    # pages yields (editable TSV/text, optional original image) one page at a time.
    root = ET.Element(f"{{{W}}}document")
    body = child(root, W, "body")
    rels = ET.Element("Relationships", xmlns=PKG)
    types = ET.Element("Types", xmlns=CT)
    for ext, mime in (("rels","application/vnd.openxmlformats-package.relationships+xml"),
                      ("png","image/png"),("xml","application/xml")):
        ET.SubElement(types,"Default",Extension=ext,ContentType=mime)
    ET.SubElement(types,"Override",PartName="/word/document.xml",
                  ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml")
    package = ET.Element("Relationships", xmlns=PKG)
    ET.SubElement(package,"Relationship",Id="rId1",Type=R+"/officeDocument",Target="word/document.xml")
    with output_file(path) as stream, ZipFile(stream,"w",ZIP_DEFLATED) as archive:
        for number, (text, image) in enumerate(pages, 1):
            if number > 1:
                child(paragraph(body,""), W, "br", **{f"{{{W}}}type":"page"})
            write_blocks(body, text)
            if image is not None:
                picture(body, image, number)
                name = f"media/page-{number}.png"
                archive.writestr("word/"+name, png(image))
                ET.SubElement(rels,"Relationship",Id=f"img{number}",Type=R+"/image",Target=name)
        section = child(body,W,"sectPr")
        child(section,W,"pgSz", **{f"{{{W}}}w":"12240", f"{{{W}}}h":"15840"})
        child(section,W,"pgMar", **{f"{{{W}}}{s}":"1440" for s in ("top","right","bottom","left")})
        for name, element in (("word/document.xml",root),("word/_rels/document.xml.rels",rels),
                              ("_rels/.rels",package),("[Content_Types].xml",types)):
            archive.writestr(name, ET.tostring(element,encoding="utf-8",xml_declaration=True))

