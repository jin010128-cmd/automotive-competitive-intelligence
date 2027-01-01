"""Minimal standards-based Word .docx; no external dependencies."""
from io import BytesIO
from zipfile import ZipFile,ZIP_DEFLATED
from xml.sax.saxutils import escape
import re
def word_bytes(markdown):
    xml=[]
    for line in markdown.splitlines():
        m=re.match(r'^(#{1,3})\s+(.*)',line)
        style='<w:pPr><w:pStyle w:val="Heading'+str(len(m[1]))+'"/></w:pPr>' if m else ''
        line=m[2] if m else line
        # Reject illegal XML controls while preserving tabs and Unicode.
        line=''.join(x for x in line if x in '\t\n\r' or ord(x)>=32 and not 0xD800<=ord(x)<=0xDFFF and ord(x) not in (0xFFFE,0xFFFF))
        xml.append('<w:p>'+style+'<w:r><w:t xml:space="preserve">'+escape(line)+'</w:t></w:r></w:p>')
    doc='<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+''.join(xml)+'<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/></w:sectPr></w:body></w:document>'
    content='<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
    rels='<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'
    b=BytesIO()
    with ZipFile(b,'w',ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml',content);z.writestr('_rels/.rels',rels);z.writestr('word/document.xml',doc)
    return b.getvalue()
