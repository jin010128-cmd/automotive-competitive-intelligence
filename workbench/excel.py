"""Single-sheet, flat XLSX compatible with spreadsheet import. No macros/formulas."""
import io,zipfile
from xml.etree.ElementTree import Element,SubElement,tostring
from .store import RELATIONSHIPS,DISPOSITIONS
NS='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
def col(n):
    out=''
    while n:n,r=divmod(n-1,26);out=chr(65+r)+out
    return out
def xlsx(name,headers,rows,choices=None):
    sheet=Element('worksheet',xmlns=NS);sd=SubElement(sheet,'sheetData')
    for i,values in enumerate([headers,*rows],1):
        row=SubElement(sd,'row',r=str(i))
        for j,value in enumerate(values,1):
            c=SubElement(row,'c',r=f'{col(j)}{i}')
            if type(value) in (int,float):SubElement(c,'v').text=str(value)
            else:
                c.set('t','inlineStr');t=SubElement(SubElement(c,'is'),'t');t.set('{http://www.w3.org/XML/1998/namespace}space','preserve');t.text=''.join(ch for ch in str(value or '') if ch in '\t\n\r' or ord(ch)>=32)
    if choices:
        dv=SubElement(sheet,'dataValidations',count=str(len(choices)))
        for j,values in choices.items():
            d=SubElement(dv,'dataValidation',type='list',allowBlank='0',showErrorMessage='1',errorStyle='stop',sqref=f'{col(j)}2:{col(j)}1048576')
            SubElement(d,'formula1').text='"'+','.join(values)+'"'
    workbook=Element('workbook',xmlns=NS,attrib={'xmlns:r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'})
    SubElement(SubElement(workbook,'sheets'),'sheet',{'name':name,'sheetId':'1','r:id':'rId1'})
    content='''<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>'''
    rel=lambda target,typ: f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/{typ}" Target="{target}"/></Relationships>'
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for filename,data in {'[Content_Types].xml':content,'_rels/.rels':rel('xl/workbook.xml','officeDocument'),'xl/_rels/workbook.xml.rels':rel('worksheets/sheet1.xml','worksheet'),'xl/workbook.xml':tostring(workbook,encoding='utf-8',xml_declaration=True),'xl/worksheets/sheet1.xml':tostring(sheet,encoding='utf-8',xml_declaration=True)}.items():z.writestr(filename,data)
    return out.getvalue()
def evidence_excel(store,tid=None):
    from .profiles import profile
    rows=store.library();links={r['id']:r for r in store.links(tid)} if tid else {}
    if tid:rows=[r for r in rows if r['id'] in links]
    headers=['证据ID','企业','产品标题','产品口径','发布日期','原文链接','阶段','与本公司关系','关系依据','关系来源','原登记摘录','当前核实摘录','事实转述','口径限制','来源类型','任务处置']
    keys=['id','company','title','product_scope','published','url','stage','relationship','relationship_reason','relationship_url','evidence','verified_quote','fact','boundary','origin']
    disposition={'pending':'待核查','monitor':'纳入监控','request_evidence':'补充证据','reject':'不采用'}
    values=[]
    for r in rows:
        # Excel includes audit rows, explicitly labeled; reject still excluded from new drafts.
        values.append([r.get(k,'') for k in keys]+[disposition.get(links.get(r['id'],{}).get('disposition'),'未关联')])
    stages=list(dict.fromkeys([*profile(store)['stages'],*sorted({r['stage'] for r in rows})]))
    # Excel validation inline list has a 255-char limit; typical configured lists fit.
    choices={8:RELATIONSHIPS,16:tuple(disposition.values())+('未关联',)}
    if len(','.join(stages))<=255 and not any(',' in a or '"' in a for a in stages):choices[7]=stages
    return xlsx('证据',headers,values,choices)
def installations_excel(store):
    cols=['id','company','period_start','period_end','product_scope','vehicle_scope','geography','basis','unit','series','quantity','share','source_url','published','boundary']
    headers=['记录ID','企业','起始日期','结束日期','产品口径','车型范围','地域','统计口径','单位','统计来源系列','装机数值','份额（%）','原文链接','发布日期','口径限制']
    return xlsx('装机量',headers,[[r[k] for k in cols] for r in store.installations()])
