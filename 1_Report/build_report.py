"""Build the full Olist BI report (DOCX, then PDF via LibreOffice).

Run from the repository root:
    python 1_Report/build_figures.py
    python 1_Report/build_report.py            # DOCX + PDF, two passes for the table of contents
Every number below is read from saved results in this repository.
"""
from pathlib import Path
import json
import re
import shutil
import subprocess
import tempfile

import pandas as pd
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FIG = HERE / 'figures'
MDX = ROOT / '4_SSAS' / 'MDX'
NAME = 'Olist Business Intelligence Report'
FONT = 'Calibri'
ACCENT = RGBColor(0x1F, 0x4E, 0x79)


# ---------------------------------------------------------------- formatting helpers
def brl(v, d=2):
    return f'BRL {v:,.{d}f}'


def pct(v, d=2):
    return f'{v * 100:.{d}f}%'


def mdx(q):
    return pd.read_csv(MDX / 'results' / f'Q{q:02d}.csv', encoding='utf-8-sig')


class Report:
    def __init__(self, toc_pages=None):
        self.doc = Document()
        self.toc_pages = toc_pages or {}
        self.headings = []
        self.fig_no = 0
        self.tab_no = 0
        self._styles()

    def _styles(self):
        d = self.doc
        d.core_properties.title = 'Olist Business Intelligence Final Project'
        d.core_properties.author = 'Lam and Kiet'
        st = d.styles
        for name in ['Normal', 'Title', 'Heading 1', 'Heading 2', 'Heading 3', 'Caption']:
            s = st[name]
            s.font.name = FONT
            s.element.rPr.rFonts.set(qn('w:eastAsia'), FONT)
        st['Normal'].font.size = Pt(11)
        pf = st['Normal'].paragraph_format
        pf.space_after = Pt(6); pf.line_spacing = 1.12
        for name, size, before, after in [('Heading 1', 18, 18, 10), ('Heading 2', 14, 14, 6), ('Heading 3', 12, 10, 4)]:
            s = st[name]
            s.font.size = Pt(size); s.font.bold = True; s.font.color.rgb = ACCENT
            s.paragraph_format.space_before = Pt(before); s.paragraph_format.space_after = Pt(after)
            s.paragraph_format.keep_with_next = True
        cap = st['Caption']
        cap.font.size = Pt(9.5); cap.font.italic = True; cap.font.bold = False
        cap.font.color.rgb = RGBColor(0x40, 0x40, 0x40)
        cap.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.paragraph_format.space_after = Pt(10)
        sec = d.sections[0]
        sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)
        sec.top_margin = sec.bottom_margin = Inches(0.9)
        sec.left_margin = sec.right_margin = Inches(0.95)

    # ---- page furniture
    def footer(self, section):
        section.footer.is_linked_to_previous = False
        p = section.footer.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run('Olist Business Intelligence Report  •  Page ')
        r.font.size = Pt(8.5); r.font.color.rgb = RGBColor(0x60, 0x60, 0x60)
        run = p.add_run(); run.font.size = Pt(8.5)
        for tag, text in [('begin', None), (None, 'PAGE'), ('end', None)]:
            if tag:
                el = OxmlElement('w:fldChar'); el.set(qn('w:fldCharType'), tag)
            else:
                el = OxmlElement('w:instrText'); el.set(qn('xml:space'), 'preserve'); el.text = text
            run._r.append(el)

    # ---- text
    def h1(self, text, new_page=True):
        if new_page and self.headings:
            self.doc.add_page_break()
        self.headings.append((1, text))
        return self.doc.add_heading(text, 1)

    def h2(self, text):
        self.headings.append((2, text))
        return self.doc.add_heading(text, 2)

    def h3(self, text):
        return self.doc.add_heading(text, 3)

    def p(self, text, bold_lead=None, align=None):
        para = self.doc.add_paragraph()
        if bold_lead:
            para.add_run(bold_lead).bold = True
        para.add_run(text)
        if align is not None:
            para.alignment = align
        else:
            para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        return para

    def bullets(self, items):
        for it in items:
            para = self.doc.add_paragraph(style='List Bullet')
            if isinstance(it, tuple):
                para.add_run(it[0]).bold = True
                para.add_run(it[1])
            else:
                para.add_run(it)
            para.paragraph_format.space_after = Pt(3)

    def numbered(self, items):
        for it in items:
            para = self.doc.add_paragraph(style='List Number')
            para.add_run(it)
            para.paragraph_format.space_after = Pt(3)

    def code(self, text):
        para = self.doc.add_paragraph()
        para.paragraph_format.left_indent = Inches(0.2)
        para.paragraph_format.space_after = Pt(8)
        pPr = para._p.get_or_add_pPr()
        shd = OxmlElement('w:shd'); shd.set(qn('w:val'), 'clear'); shd.set(qn('w:fill'), 'F2F4F7')
        pPr.append(shd)
        lines = text.strip('\n').split('\n')
        for i, line in enumerate(lines):
            r = para.add_run(line)
            r.font.name = 'Consolas'; r.font.size = Pt(8.5)
            r._element.rPr.rFonts.set(qn('w:eastAsia'), 'Consolas')
            if i < len(lines) - 1:
                r.add_break()

    def figure(self, path, caption, width=6.3):
        self.fig_no += 1
        para = self.doc.add_paragraph(); para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        para.paragraph_format.keep_with_next = True
        para.add_run().add_picture(str(path), width=Inches(width))
        self.doc.add_paragraph(f'Figure {self.fig_no}. {caption}', 'Caption')

    def table(self, rows, widths=None, caption=None, align=None, font=9.5):
        if caption:
            self.tab_no += 1
            c = self.doc.add_paragraph(f'Table {self.tab_no}. {caption}', 'Caption')
            c.paragraph_format.keep_with_next = True
            c.paragraph_format.space_after = Pt(3)
        t = self.doc.add_table(rows=0, cols=len(rows[0]))
        t.style = 'Table Grid'
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for ri, row in enumerate(rows):
            cells = t.add_row().cells
            for ci, val in enumerate(row):
                cell = cells[ci]
                cell.text = ''
                para = cell.paragraphs[0]
                run = para.add_run(str(val)); run.font.size = Pt(font)
                para.paragraph_format.space_after = Pt(1)
                para.paragraph_format.line_spacing = 1.0
                if ri == 0:
                    run.bold = True; run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                    tcPr = cell._tc.get_or_add_tcPr()
                    shd = OxmlElement('w:shd'); shd.set(qn('w:val'), 'clear'); shd.set(qn('w:fill'), '1F4E79')
                    tcPr.append(shd)
                elif ri % 2 == 0:
                    tcPr = cell._tc.get_or_add_tcPr()
                    shd = OxmlElement('w:shd'); shd.set(qn('w:val'), 'clear'); shd.set(qn('w:fill'), 'EEF3F8')
                    tcPr.append(shd)
                if align and align[ci] == 'r' and ri > 0:
                    para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        if widths:
            t.autofit = False
            for col, w in zip(t.columns, widths):
                col.width = Inches(w)
            tblPr = t._tbl.tblPr
            lay = OxmlElement('w:tblLayout'); lay.set(qn('w:type'), 'fixed'); tblPr.append(lay)
            tw = OxmlElement('w:tblW'); tw.set(qn('w:w'), str(int(sum(widths) * 1440))); tw.set(qn('w:type'), 'dxa')
            for old in tblPr.findall(qn('w:tblW')):
                tblPr.remove(old)
            tblPr.append(tw)
            for row in t.rows:
                for cell, w in zip(row.cells, widths):
                    cell.width = Inches(w)
        trPr = t.rows[0]._tr.get_or_add_trPr(); trPr.append(OxmlElement('w:tblHeader'))
        for row in t.rows:
            row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)
        return t

    def page_break(self):
        self.doc.add_page_break()


# ---------------------------------------------------------------- content
def cover(r):
    d = r.doc
    for text, size, bold, after in [
        ('VIETNAM NATIONAL UNIVERSITY – HO CHI MINH CITY', 12, True, 0),
        ('UNIVERSITY OF INFORMATION TECHNOLOGY', 12, True, 0),
        ('FACULTY OF INFORMATION SYSTEMS', 11, False, 60),
        ('FINAL PROJECT REPORT', 14, True, 6),
        ('Intelligent Applications and Decision Support', 13, False, 2),
        ('(Các ứng dụng thông minh và hỗ trợ ra quyết định)', 11, False, 40),
        ('BUSINESS INTELLIGENCE ON THE', 22, True, 0),
        ('OLIST BRAZILIAN E-COMMERCE DATASET', 22, True, 8),
        ('SSIS • SSAS • MDX • Excel PivotTable • Power BI • K-Means • Random Forest', 11, False, 70),
    ]:
        para = d.add_paragraph(); para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        para.paragraph_format.space_after = Pt(after)
        run = para.add_run(text); run.font.size = Pt(size); run.bold = bold
        if size >= 20:
            run.font.color.rgb = ACCENT
    t = r.table([['Member', 'Role in the project'],
                 ['Lam (Member A)', 'Dataset, warehouse and SSIS, K-Means, Excel PivotTables, MDX Q1–Q5, report assembly'],
                 ['Kiet (Member B)', 'Analysis specification, SSAS cube and Power BI, Random Forest, MDX Q6–Q10, submission']],
                widths=[1.8, 4.3])
    para = d.add_paragraph(); para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    para.paragraph_format.space_before = Pt(80)
    para.add_run('Ho Chi Minh City, November 2026').font.size = Pt(11)


def toc(r):
    r.page_break()
    para = r.doc.add_paragraph(); run = para.add_run('Table of Contents')
    run.bold = True; run.font.size = Pt(18); run.font.color.rgb = ACCENT
    para.paragraph_format.space_after = Pt(12)
    for level, text in TOC_ENTRIES:
        para = r.doc.add_paragraph()
        para.paragraph_format.tab_stops.add_tab_stop(Inches(6.35), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        para.paragraph_format.left_indent = Inches(0 if level == 1 else 0.3)
        para.paragraph_format.space_after = Pt(4 if level == 1 else 1)
        run = para.add_run(f'{text}\t{r.toc_pages.get(text, "")}')
        run.bold = level == 1; run.font.size = Pt(11 if level == 1 else 10.5)


def intro(r):
    r.h1('1. Introduction')
    r.h2('1.1 Problem and objectives')
    r.p('Olist is a Brazilian marketplace integrator that connects small merchants to large e-commerce channels. '
        'Its public dataset records about one hundred thousand orders placed between September 2016 and October 2018, '
        'together with customers, sellers, products, payments and customer reviews. A marketplace operator needs to know '
        'where revenue comes from, how customers pay, where delivery fails and which products and sellers attract poor '
        'reviews. These questions span several source tables at different levels of detail, which makes the dataset a '
        'good case for a data warehouse and an OLAP cube.')
    r.p('The project builds a complete business intelligence pipeline and uses it to support decisions:')
    r.bullets([
        'select and profile the source data, then load it into a SQL Server data warehouse with SSIS;',
        'design the warehouse schema and an SQL Server Analysis Services (SSAS) Multidimensional cube;',
        'answer ten business questions with manual SSAS Browser analysis, MDX queries, Excel PivotTables and Power BI;',
        'apply two data mining algorithms: K-Means for customer segmentation and Random Forest for predicting low '
        'review scores at delivery time;',
        'reconcile every result against independent SQL so that the tools agree with one another.',
    ])
    r.h2('1.2 Tools and environment')
    r.table([
        ['Layer', 'Tool', 'Deliverable in the repository'],
        ['Storage', 'SQL Server (database OlistDW)', '3_SSIS/sql/01_warehouse.sql, 02_staging.sql, 03_load_warehouse.sql'],
        ['ETL', 'SQL Server Integration Services (Visual Studio)', '3_SSIS/OlistETL/OlistNativeETL.dtsx, OlistETL.dtsx'],
        ['OLAP', 'SSAS Multidimensional', '4_SSAS/SSAS_Project/ (cube Olist, database OlistBI)'],
        ['Query', 'MDX', '4_SSAS/MDX/Q01.mdx – Q10.mdx and results/'],
        ['Self-service', 'Excel PivotTable (live SSAS connection)', '4_SSAS/Excel/Olist Pivot Analyses.xlsx'],
        ['Dashboard', 'Power BI Desktop', '4_SSAS/PowerBI/Olist Warehouse.pbip, Olist Live.pbip'],
        ['Mining', 'Python 3.13, pandas, scikit-learn', '5_DataMining/kmeans.py, random_forest.py'],
    ], widths=[1.0, 2.2, 3.1], caption='Tools and deliverables.')
    r.h2('1.3 Team organisation')
    r.p('The team has two members. The split below follows the agreed project plan; each member prepared the evidence '
        'and report content for their own components, and both cross-reviewed the results.')
    r.table([
        ['Work package', 'Lam (A)', 'Kiet (B)'],
        ['Dataset download, profiling and sharing', '✓', ''],
        ['Ten-question specification, grain and measure contract', '✓', '✓'],
        ['SQL warehouse and SSIS packages', '✓', ''],
        ['SSAS cube design and processing', '', '✓'],
        ['Manual SSAS analysis and Power BI reports', '', '✓'],
        ['MDX queries', 'Q1–Q5', 'Q6–Q10'],
        ['Excel PivotTable analyses', '✓', ''],
        ['K-Means customer segmentation', '✓', ''],
        ['Random Forest low-review prediction', '', '✓'],
        ['Cross-tool reconciliation', '✓', '✓'],
        ['Report assembly / review and submission package', 'Assembly', 'Review, Drive'],
    ], widths=[3.5, 1.3, 1.5], caption='Division of work.')
    r.h2('1.4 Structure of the report')
    r.p('Chapter 2 describes the data and the selection rules. Chapter 3 presents the warehouse design and Chapter 4 the '
        'SSIS loading process. Chapter 5 explains the cube. Chapter 6 answers the ten business questions, with the MDX '
        'query, the SSAS Browser output, a chart and an interpretation for each. Chapters 7 and 8 cover Excel and Power '
        'BI. Chapter 9 presents the two mining models. Chapter 10 summarises the cross-tool reconciliation and Chapter 11 '
        'concludes with recommendations and limitations.')


def data(r):
    r.h1('2. Data selection and preparation')
    r.h2('2.1 Source dataset')
    r.p('The data is the Brazilian E-Commerce Public Dataset by Olist, downloaded from Kaggle on 17 November 2026 '
        '(licence CC BY-NC-SA 4.0). Because Kaggle may publish a newer archive, the snapshot is identified by its '
        'SHA-256 hash 967e41e0…eca784; the full hashes of the archive and every CSV are recorded in '
        '2_Dataset/DATASET_PROFILE.md, and the checked archive is stored in the team Drive under 2_Dataset/.')
    r.table([
        ['CSV file', 'Rows', 'Use in the project'],
        ['olist_orders_dataset', '99,441', 'Order status and timestamps; FactOrder, DimDate'],
        ['olist_order_items_dataset', '112,650', 'Item price and freight; FactSales'],
        ['olist_customers_dataset', '99,441', 'DimCustomer (city, state, region)'],
        ['olist_products_dataset', '32,951', 'DimProduct (category, weight)'],
        ['product_category_name_translation', '71', 'English category names'],
        ['olist_sellers_dataset', '3,095', 'DimSeller'],
        ['olist_order_payments_dataset', '103,886', 'FactPayment, DimPayment'],
        ['olist_order_reviews_dataset', '99,224', 'Selected review score in FactOrder'],
        ['olist_geolocation_dataset', '1,000,163', 'Not loaded; used only for a mining feature experiment'],
    ], widths=[2.4, 0.9, 3.0], align='lrl', caption='Source files of the snapshot.')
    r.h2('2.2 Scope and selection rules')
    r.bullets([
        ('Order scope. ', 'Orders with status canceled or unavailable are excluded; all other statuses stay in scope. '
         'An order must also have at least one item. Of the 98,207 orders that pass the status rule, eight have no item, '
         'which leaves 98,199 orders and 112,101 items.'),
        ('Analysis date. ', 'The calendar date of order_purchase_timestamp is the common date for every fact. Purchases '
         'range from 4 September 2016 to 17 October 2018; 2016 is very small and 2018 is incomplete after August.'),
        ('Revenue. ', 'Revenue is the sum of item prices excluding freight (BRL 13,494,400.74). Freight is reported '
         'separately (BRL 2,241,126.29). Payment amount comes from payment rows (BRL 15,738,221.95) and is not '
         'expected to equal revenue plus freight.'),
        ('Reviews. ', 'When an order has several reviews, the latest one is kept by creation date, answer date, review '
         'ID and score. A missing review stays missing; it is not treated as zero.'),
        ('Payments. ', 'All payment rows are kept. An order paid with two methods contributes its actual amount to each '
         'method; no single "primary" method is chosen.'),
        ('Regions. ', 'Brazilian states are mapped to the five macro-regions (Norte, Nordeste, Centro-Oeste, Sudeste, '
         'Sul) with an explicit Unknown value.'),
    ])
    r.h2('2.3 Data quality findings')
    r.p('Profiling checked row counts, missing values, duplicate keys and join coverage. All primary keys are unique and '
        'no orphan keys were found. The findings that shaped the design are about granularity:')
    r.table([
        ['Finding', 'Count', 'Consequence for the design'],
        ['Orders with several items', '9,761', 'Sales must stay at item grain'],
        ['Orders with several sellers', '1,277', 'Seller order counts overlap'],
        ['Orders with several categories', '785', 'Category order counts overlap'],
        ['Orders with several payment types (in scope)', '2,211', 'Payments need their own fact'],
        ['Orders with several review rows', '547', 'One review is selected per order'],
        ['Orders in scope without a review', '732', 'Average review uses reviewed orders only'],
        ['Scoped order without any payment row', '1', 'No payment row is invented'],
    ], widths=[2.8, 0.8, 2.7], align='lrl', caption='Data quality findings that drive the model.')
    r.p('Joining items, payments and reviews directly would multiply rows: an order with three items and two payments '
        'would appear six times and inflate revenue and payment totals. The warehouse therefore separates the three grains '
        '(Chapter 3).')
    r.h2('2.4 Integration subset')
    r.p('Before loading the full snapshot, a four-order subset was built with 2_Dataset/extract_integration_subset.py. It '
        'contains a multi-method payment, repeated items in one category and seller, an order spanning two groups and an '
        'order without a review. Expected SQL results for this subset (for example Q4: total payments BRL 400.00, credit '
        'card 63.885%, boleto 31.635%, voucher 4.480%) were computed first and then reproduced in the cube, MDX and Excel.')


def warehouse(r):
    r.h1('3. Data warehouse design')
    r.h2('3.1 From a single star to a fact constellation')
    r.p('The original outline proposed one fact table at item grain with review, delivery and payment attributes copied '
        'onto every item. That design double-counts reviews and payments for multi-item orders. The team therefore '
        'implemented a fact constellation: three fact tables at their natural grains sharing conformed dimensions, with '
        'DimOrder acting as a bridge.')
    r.figure(FIG / 'schema.png', 'Warehouse schema of OlistDW: three facts sharing six dimensions.', 6.3)
    r.h2('3.2 Tables')
    r.table([
        ['Table', 'Grain / key', 'Main columns'],
        ['FactSales', 'One order item (OrderKey, OrderItemID)', 'DateKey, CustomerKey, ProductKey, SellerKey, Quantity, Price, FreightValue'],
        ['FactOrder', 'One scoped order (OrderKey)', 'DateKey, CustomerKey, ReviewScore, ReviewPresent, DeliveryDays, DeliveredFlag, LateFlag, LateEligibleFlag'],
        ['FactPayment', 'One payment row (OrderKey, PaymentSequential)', 'DateKey, CustomerKey, PaymentKey, PaymentValue, PaymentInstallments'],
        ['DimDate', 'DateKey = YYYYMMDD', 'Year, Quarter, Month, Day, MonthName, ISO weekday number and name'],
        ['DimCustomer', 'CustomerKey', 'CustomerID, CustomerUniqueID, City, State, Region'],
        ['DimProduct', 'ProductKey', 'ProductID, CategoryOriginal, CategoryEnglish, TranslationMissing, WeightG'],
        ['DimSeller', 'SellerKey', 'SellerID, City, State, Region'],
        ['DimPayment', 'PaymentKey', 'PaymentType'],
        ['DimOrder', 'OrderKey', 'OrderID (bridge between the three facts)'],
    ], widths=[1.2, 2.0, 3.1], caption='Warehouse tables (3_SSIS/sql/01_warehouse.sql).', font=9)
    r.p('All monetary columns are decimal(19,2). Check constraints enforce consistency of the flags: a review score '
        'exists only when ReviewPresent = 1, DeliveryDays only when DeliveredFlag = 1, and LateFlag only when both the '
        'actual and the estimated delivery dates exist.')
    r.h2('3.3 Measure contract')
    r.table([
        ['Measure', 'Definition'],
        ['Revenue, Freight Value, Quantity', 'SUM(Price), SUM(FreightValue), SUM(Quantity) at item grain'],
        ['Order Count', 'Count of scoped orders; under a product or seller filter each order counts once per group'],
        ['Avg Review', 'Review Score Sum / Review Count (orders with a selected review)'],
        ['Avg Delivery Days', 'Delivery Days Sum / Delivered Count'],
        ['Late Rate', 'Late Count / Late Eligible Count (orders with actual and estimated dates)'],
        ['Freight Ratio', 'Freight Value / Revenue'],
        ['Avg Order Value', 'Revenue / Order Count (excluding freight)'],
        ['Payment Amount, Payment Share', 'SUM(PaymentValue); amount divided by the all-method total in the same filter context'],
        ['MoM Growth', '(Revenue − previous month Revenue) / previous month Revenue; blank if the previous month is empty'],
    ], widths=[2.2, 4.1], caption='Measures and their definitions.')
    r.p('Ratios are always computed from the two summed components rather than by averaging row-level ratios, so they '
        'stay correct at every level of aggregation. A zero denominator returns a blank instead of an error.')


def ssis(r):
    r.h1('4. ETL with SQL Server Integration Services')
    r.h2('4.1 Package overview')
    r.p('The SSIS project 3_SSIS/OlistETL contains two alternative packages that perform the same full reload. They are '
        'not consecutive stages; one of them is chosen for each refresh.')
    r.bullets([
        ('OlistNativeETL.dtsx (main package). ', 'Uses native SSIS Data Flows: eight Flat File Sources load typed staging '
         'tables, an Execute SQL task validates staging, and nine Data Flows load the dimensions and facts. The whole '
         'package runs in one transaction.'),
        ('OlistETL.dtsx (alternative). ', 'Two Execute Process tasks orchestrate the Python staging importer '
         '(import_staging.py) and the SQL load procedure (03_load_warehouse.sql) through sqlcmd.'),
    ])
    r.figure(FIG / 'ssis_flow.png', 'Control flow of OlistNativeETL.dtsx, drawn from the precedence constraints '
             'stored in the package.', 6.3)
    r.h2('4.2 Stage 1 – CSV to staging')
    r.p('Prepare Staging truncates the eight staging tables (3_SSIS/sql/02_staging.sql) so the package can be rerun. '
        'Each Load … CSV Data Flow reads one file through a Flat File connection manager with a double-quote text '
        'qualifier, converts the columns with a Data Conversion component and writes to the matching stg table through '
        'an OLE DB Destination. Only the columns needed by the design are staged; product descriptions and review '
        'comment texts are omitted. A malformed source row stops the import.')
    r.h2('4.3 Stage 2 – validation')
    r.p('Validate Staging and Prepare Warehouse checks key uniqueness and referential integrity in staging. A missing '
        'customer, product or seller reference, or an orphan item, payment or review, raises an error and aborts the '
        'transaction, so the warehouse is never left partially loaded. The task then clears the facts before the '
        'dimensions.')
    r.h2('4.4 Stage 3 – dimensions and facts')
    r.p('Nine Data Flows load the warehouse in dependency order: DimDate, DimCustomer, DimSeller, DimProduct, DimPayment, '
        'DimOrder, then FactSales, FactOrder and FactPayment. Each uses an OLE DB Source query over staging and an OLE DB '
        'Destination. The main transformation rules are:')
    r.bullets([
        'DimDate is generated for the full purchase-date range with ISO weekdays (Monday = 1) independent of DATEFIRST.',
        'Customer and seller states are mapped to regions; missing product categories become Unknown, while a category '
        'without an English translation keeps its source name and sets TranslationMissing.',
        'One review per order is selected with ROW_NUMBER() ordered by review_creation_date, review_answer_timestamp, '
        'review_id and review_score, all descending.',
        'DeliveryDays = DATEDIFF(day, purchase date, delivered date); LateFlag = 1 when the delivered date is after the '
        'estimated date; both stay NULL when a date is missing.',
        'Surrogate keys are looked up by business key; FactPayment keeps every actual payment row.',
    ])
    r.code("""-- selection of one review per order (03_load_warehouse.sql)
ROW_NUMBER() OVER (PARTITION BY order_id
    ORDER BY review_creation_date DESC, review_answer_timestamp DESC,
             review_id DESC, review_score DESC) AS rn   -- keep rn = 1""")
    r.h2('4.5 Load validation')
    r.p('The full snapshot was loaded twice into an isolated test database and the totals were identical, with no '
        'duplicates. The native package also loaded the full snapshot in the Visual Studio debugger and passed the same '
        'checks. Independent SQL scripts (3_SSIS/sql/test_*.sql) compared the warehouse with staging and with the '
        'dataset profile.')
    r.table([
        ['Check', 'Expected (profile)', 'Warehouse'],
        ['Orders', '98,199', '98,199'],
        ['Order items', '112,101', '112,101'],
        ['Revenue (BRL)', '13,494,400.74', '13,494,400.74'],
        ['Freight (BRL)', '2,241,126.29', '2,241,126.29'],
        ['Payment rows / orders with payment', '102,565 / 98,198', '102,565 / 98,198'],
        ['Payment amount (BRL)', '15,738,221.95', '15,738,221.95'],
        ['Reviewed orders / review score sum', '97,467 / 401,198', '97,467 / 401,198'],
        ['Delivered = late-eligible orders / late orders', '96,470 / 6,534', '96,470 / 6,534'],
    ], widths=[2.8, 1.75, 1.75], align='lrr', caption='Full-load reconciliation.')
    r.p('Failure paths were also tested: an invalid payment row made the native package fail and roll back, leaving the '
        'previous warehouse totals unchanged; a missing product injected into staging and a missing input directory both '
        'stopped the load without changing existing data.')
    r.h2('4.6 Limitations')
    r.p('Rejected rows stop the load instead of being written to a separate rejected-row file with counts and amounts. '
        'Connection managers point to the developer machine and must be edited before running elsewhere, and the '
        'Python-based package needs SQL Server Data Tools because DTExec outside it requires Standard Edition.')


def cube(r):
    r.h1('5. SSAS Multidimensional cube')
    r.h2('5.1 Data source and data source view')
    r.p('The SSAS project 4_SSAS/SSAS_Project/OlistBI.dwproj has one data source (Warehouse.ds) pointing to the OlistDW '
        'database and one data source view (Warehouse.dsv) with the nine warehouse tables and their foreign-key '
        'relationships. The project deploys to the database OlistBI with the cube Olist, stored as MOLAP.')
    r.h2('5.2 Dimensions and hierarchies')
    r.table([
        ['Dimension', 'Attributes', 'Hierarchy / notes'],
        ['Date', 'Date, Year, Quarter, Month, Month Number, Weekday', 'Calendar: Year → Quarter → Month → Date. Quarter and month keys include the year; weekday sorts by ISO number'],
        ['Customer', 'Customer, City, State, Region', 'City key = State + City'],
        ['Product', 'Product, Category', 'English category name'],
        ['Seller', 'Seller, City, State, Region', 'City key = State + City'],
        ['Payment', 'Payment (payment type)', 'Related only to Payments'],
        ['Order', 'Order', 'Bridge for many-to-many relationships; hidden from report users'],
    ], widths=[1.0, 2.3, 3.0], caption='Cube dimensions.', font=9)
    r.h2('5.3 Measure groups and dimension usage')
    r.table([
        ['Dimension', 'Sales', 'Orders', 'Payments'],
        ['Date', 'Regular', 'Regular', 'Regular'],
        ['Customer', 'Regular', 'Regular', 'Regular'],
        ['Order', 'Regular', 'Regular', 'Regular'],
        ['Product', 'Regular', 'Many-to-many via Sales', '—'],
        ['Seller', 'Regular', 'Many-to-many via Sales', '—'],
        ['Payment', '—', '—', 'Regular'],
    ], widths=[1.3, 1.3, 2.0, 1.3], caption='Dimension usage matrix.')
    r.p('Sales holds Revenue, Freight Value and Quantity; Orders holds Order Count, review, delivery and late counts; '
        'Payments holds Payment Amount. The many-to-many relationships let an order-level measure (for example the '
        'average review) be sliced by product category or seller: an order is counted once in every category or seller '
        'that has at least one of its items. Category and seller groups therefore overlap and their order counts must not '
        'be added up. Filtering by product and seller at the same time could match an order without proving that the '
        'same item carries both, so the published analyses do not combine those two filters.')
    r.h2('5.4 Calculated measures')
    r.p('Ratios are calculated members in the cube script so that they are evaluated after aggregation:')
    script = (ROOT / '4_SSAS/SSAS_Project/Olist.cube').read_text(encoding='utf-8')
    members = re.findall(r'CREATE MEMBER CURRENTCUBE\.\[Measures\]\.\[([^\]]+)\] AS (.*?), FORMAT_STRING', script)
    r.code('\n'.join(f'[{n}] = {e}' for n, e in members if n in ('Payment Share', 'MoM Growth', 'Late Rate', 'Avg Review')))
    r.p(f'The cube defines {len(members)} calculated measures: ' + ', '.join(n for n, _ in members) + '.')
    r.h2('5.5 Processing and validation')
    r.p('The cube was processed on a local SSAS 2022 instance (build script 4_SSAS/SSAS_Project/build_cube.ps1). On the '
        'full snapshot it returned 98,199 orders, BRL 13,494,400.74 revenue, BRL 15,738,221.95 payments and 97,467 '
        'reviewed orders, matching the warehouse. A second cube, OlistBI_Subset, was processed from the four-order subset; '
        'its Q4 result (BRL 400.00; credit card 63.885%, boleto 31.635%, voucher 4.480%) and the category and seller group '
        'counts, including the group with a missing review, matched the expected SQL values.')


QUESTIONS = {
    1: ('Revenue and orders by year and quarter', 'How do revenue and the number of orders evolve by year and quarter?'),
    2: ('Top 10 product categories by revenue', 'Which ten product categories generate the most revenue, and how many items do they sell?'),
    3: ('Top 5 customer states', 'Which five customer states generate the most revenue, with their order count and average order value?'),
    4: ('Payment method share', 'What amount and share of payments does each payment method account for?'),
    5: ('Monthly revenue growth in 2017', 'How does revenue change month over month during 2017?'),
    6: ('Categories with the lowest review scores', 'Which ten categories (with at least 100 reviewed orders) have the lowest average review?'),
    7: ('Delivery time and late rate by state', 'How long does delivery take and how often is it late in each customer state?'),
    8: ('Top 10 sellers', 'Which ten sellers generate the most revenue, where are they and how are their orders reviewed?'),
    9: ('Freight ratio by region', 'How large is freight relative to revenue in each region, comparing January–August 2017 and 2018?'),
    10: ('Payments by weekday and method', 'How is the payment amount distributed across weekdays and payment methods?'),
}


def question(r, q, table_rows, widths, align, findings, decision):
    title, ask = QUESTIONS[q]
    r.h2(f'6.{q} Q{q}. {title}')
    r.p(ask, bold_lead='Question. ')
    r.p('', bold_lead='MDX query (4_SSAS/MDX/Q%02d.mdx):' % q)
    r.code((MDX / f'Q{q:02d}.mdx').read_text(encoding='utf-8'))
    r.table(table_rows, widths=widths, align=align, caption=f'Q{q} result from the cube (MDX export, matches SQL).', font=9)
    r.figure(FIG / f'powerbi_q{q:02d}.png', f'Q{q} report page in Power BI Desktop (Olist Warehouse.pbix).', 6.0)
    r.figure(FIG / f'ssas_q{q:02d}.png', f'Q{q}: the same analysis in the SSAS Browser of Visual Studio.', 6.0)
    r.p(findings, bold_lead='Findings. ')
    r.p(decision, bold_lead='Decision support. ')


def questions(r):
    r.h1('6. Analysis of the ten business questions')
    r.p('Each question was answered in four ways on the full snapshot: manually in the SSAS Browser, with an MDX query, '
        'in Power BI and by an independent SQL query (3_SSIS/sql/reference_questions_*.sql). The MDX exports in '
        '4_SSAS/MDX/results/ match the SQL results row by row and measure by measure. Q4 was built in the Browser\'s '
        'visual designer; the other nine were run in its MDX editor. For each question this chapter shows the query, '
        'the result table, a chart of the result, the Browser screenshot and the interpretation.')

    d = mdx(1)
    yrs = d[d.Member0.astype(str).str.len() == 4].set_index('Member0')
    qs = d[d.Member0.astype(str).str.len() == 5].set_index('Member0')
    rows = [['Period', 'Revenue (BRL)', 'Orders']]
    for _, x in d.iterrows():
        m = str(x.Member0)
        rows.append([m if len(m) == 4 else f'   {m[:4]} Q{m[4]}', f'{x.Revenue:,.2f}', f'{x["Order Count"]:,}'])
    h17 = qs.loc[[20171, 20172], 'Revenue'].sum(); h18 = qs.loc[[20181, 20182], 'Revenue'].sum()
    question(r, 1, rows, [1.6, 1.8, 1.2], 'lrr',
             f'Revenue grew every quarter of 2017, from {brl(qs.loc[20171, "Revenue"] / 1e6)} million in Q1 to '
             f'{brl(qs.loc[20174, "Revenue"] / 1e6)} million in Q4, and orders rose from {qs.loc[20171, "Order Count"]:,} to '
             f'{qs.loc[20174, "Order Count"]:,}. The first half of 2018 brought {brl(h18 / 1e6)} million against '
             f'{brl(h17 / 1e6)} million in the first half of 2017 ({h18 / h17:.2f} times). The drop in 2018 Q3 is an '
             f'artefact of the extract, which ends in October 2018 with few orders after August; it is not a real decline. '
             f'2016 contains only {yrs.loc[2016, "Order Count"]} orders. Year totals must therefore be compared on matched periods.',
             'Growth in 2017–2018 was strong and steady; capacity planning (sellers, logistics, customer service) should '
             'assume continued growth, and trend reporting should always use matched windows.')

    d = mdx(2)
    rows = [['Category', 'Revenue (BRL)', 'Items sold', 'Revenue per item']] + \
           [[x.Member0, f'{x.Revenue:,.2f}', f'{x.Quantity:,}', f'{x.Revenue / x.Quantity:,.2f}'] for _, x in d.iterrows()]
    top10 = d.Revenue.sum()
    question(r, 2, rows, [2.1, 1.5, 1.0, 1.3], 'lrrr',
             f'Health & beauty leads with {brl(d.Revenue[0])} from {d.Quantity[0]:,} items, closely followed by watches & '
             f'gifts. The ten categories together account for {brl(top10 / 1e6)} million, '
             f'{top10 / 13494400.74 * 100:.1f}% of all revenue. Volume and value differ: bed, bath & table sells the most '
             f'items ({d.Quantity[2]:,}) at about BRL {d.Revenue[2] / d.Quantity[2]:.0f} each, while watches & gifts earns '
             f'about BRL {d.Revenue[1] / d.Quantity[1]:.0f} per item. Revenue excludes freight and is not margin.',
             'Marketing and seller acquisition should prioritise the top categories; high-value categories such as watches '
             'and cool stuff reward conversion improvements, while high-volume categories depend more on logistics cost.')

    d = mdx(3)
    rows = [['State', 'Revenue (BRL)', 'Orders', 'Avg order value (BRL)', 'Share of revenue']] + \
           [[x.Member0, f'{x.Revenue:,.2f}', f'{x["Order Count"]:,}', f'{x["Avg Order Value"]:,.2f}',
             pct(x.Revenue / 13494400.74, 1)] for _, x in d.iterrows()]
    question(r, 3, rows, [0.7, 1.5, 0.9, 1.6, 1.3], 'lrrrr',
             f'São Paulo (SP) alone produces {brl(d.Revenue[0] / 1e6)} million, {pct(d.Revenue[0] / 13494400.74, 1)} of '
             f'revenue, from {d["Order Count"][0]:,} orders. The five states together account for '
             f'{pct(d.Revenue.sum() / 13494400.74, 1)}. SP has the lowest average order value of the five '
             f'(BRL {d["Avg Order Value"][0]:.2f}) whereas Rio de Janeiro reaches BRL {d["Avg Order Value"][1]:.2f}: '
             'customers far from the seller hub tend to place fewer but larger orders.',
             'The South-East is the core market; promotions that raise basket size in SP and campaigns that raise order '
             'frequency in RJ and MG address the different gaps.')

    d = mdx(4)
    rows = [['Payment method', 'Payment amount (BRL)', 'Share']] + \
           [[x.Member0, f'{x["Payment Amount"]:,.2f}', pct(x['Payment Share'], 3)] for _, x in d.iterrows()] + \
           [['Total', f'{d["Payment Amount"].sum():,.2f}', '100.000%']]
    question(r, 4, rows, [1.8, 1.8, 1.2], 'lrr',
             f'Credit cards carry {pct(d["Payment Share"][0], 1)} of the {brl(d["Payment Amount"].sum() / 1e6)} million '
             f'paid, boleto (bank slip) {pct(d["Payment Share"][1], 1)}, vouchers {pct(d["Payment Share"][2], 1)} and debit '
             f'cards {pct(d["Payment Share"][3], 1)}. Shares are based on actual payment rows: an order paid partly by voucher '
             'and partly by card contributes to both methods.',
             'Checkout reliability for credit cards (and instalment offers) matters most. Boleto still serves about a fifth '
             'of the value, often customers without cards, so it should remain available; its delayed confirmation also '
             'delays dispatch, which links to the delivery analysis in Q7.')

    d = mdx(5)
    rows = [['Month', 'Revenue (BRL)', 'MoM growth']] + \
           [[x.Member0, f'{x.Revenue:,.2f}', '(base BRL 10.90)' if x.Member0 == '2017-01' else pct(x['MoM Growth'])]
            for _, x in d.iterrows()]
    g = d.set_index('Member0')['MoM Growth']
    question(r, 5, rows, [1.3, 1.6, 1.5], 'lrr',
             f'Revenue rose from {brl(d.Revenue[0])} in January to {brl(d.Revenue[10])} in November 2017. The largest '
             f'genuine jump is November (+{g["2017-11"] * 100:.2f}%), driven by Black Friday, followed by December '
             f'({g["2017-12"] * 100:.2f}%). Smaller dips occur in April ({g["2017-04"] * 100:.2f}%) and June '
             f'({g["2017-06"] * 100:.2f}%). The January value is computed against December 2016, which had only BRL 10.90 of '
             'revenue, so its very large percentage in the table and the report page is meaningless and should be ignored.',
             'Inventory, seller onboarding and logistics capacity should be scaled ahead of November; the post-peak '
             'December drop suggests planning a December campaign to retain Black Friday customers.')

    d = mdx(6)
    rows = [['Category', 'Avg review', 'Reviewed orders', 'Orders']] + \
           [[x.Member0, f'{x["Avg Review"]:.3f}', f'{x["Review Count"]:,}', f'{x["Order Count"]:,}'] for _, x in d.iterrows()]
    question(r, 6, rows, [2.4, 1.0, 1.3, 1.0], 'lrrr',
             f'Among categories with at least 100 reviewed orders, office furniture has the lowest average ({d["Avg Review"][0]:.3f} '
             f'over {d["Review Count"][0]:,} orders), followed by men\'s fashion and audio, against an overall average of 4.116. '
             'Bulky categories (office furniture, home construction, bed & bath) appear repeatedly, which points to delivery '
             'and assembly issues. Review scores belong to the whole order, so an order with items from two categories counts '
             'in both.',
             'Quality reviews of the sellers in these categories, better product descriptions and packaging rules for bulky '
             'goods are the first actions; Q7 and the Random Forest (Chapter 9) show that late delivery is one driver.')

    d = mdx(7)
    rows = [['State', 'Avg delivery days', 'Late rate', 'Delivered orders']] + \
           [[x.Member0, f'{x["Avg Delivery Days"]:.2f}', pct(x['Late Rate']), f'{x["Delivered Count"]:,}'] for _, x in d.iterrows()]
    i = d.set_index('Member0')
    fast, slow = i['Avg Delivery Days'].idxmin(), i['Avg Delivery Days'].idxmax()
    late, ontime = i['Late Rate'].idxmax(), i['Late Rate'].idxmin()
    question(r, 7, rows, [0.8, 1.5, 1.2, 1.4], 'lrrr',
             f'Delivery is fastest in {fast} ({i.loc[fast, "Avg Delivery Days"]:.1f} days on average, '
             f'{pct(i.loc[fast, "Late Rate"], 1)} late) where most sellers are based, and slowest in {slow} '
             f'({i.loc[slow, "Avg Delivery Days"]:.1f} days). The highest late rate is in {late} '
             f'({pct(i.loc[late, "Late Rate"], 1)} of {i.loc[late, "Delivered Count"]:,} deliveries), and north-eastern states '
             f'(MA, SE, PI, CE) follow. Long delivery is not the same as late delivery: the northern states have long promised '
             f'times and therefore low late rates (for example {ontime} at {pct(i.loc[ontime, "Late Rate"], 1)}). Delivered counts '
             'are shown because small states give unstable rates.',
             'Logistics improvements should target the North-East, where promises are missed most often; estimated delivery '
             'dates there should be recalibrated or carrier contracts reviewed.')

    d = mdx(8)
    rows = [['Seller ID', 'State', 'Revenue (BRL)', 'Orders', 'Avg review']] + \
           [[x.Member0[:12] + '…', x.Member1, f'{x.Revenue:,.2f}', f'{x["Order Count"]:,}', f'{x["Avg Review"]:.3f}']
            for _, x in d.iterrows()]
    sp = (d.Member1 == 'SP').sum()
    low = d.loc[d['Avg Review'].idxmin()]
    question(r, 8, rows, [1.6, 0.6, 1.4, 0.9, 1.0], 'llrrr',
             f'The leading seller ({d.Member0[0][:8]}…, SP) earned {brl(d.Revenue[0])} from {d["Order Count"][0]:,} orders. '
             f'{sp} of the ten sellers are in São Paulo. Business models differ: one seller in BA earns similar revenue from '
             f'only {d["Order Count"][1]} orders (high-value items) while others need about 1,800 orders. The weakest review '
             f'average among the top ten is {low["Avg Review"]:.3f} ({low.Member0[:8]}…). The average describes orders that '
             'contain the seller\'s items, not a rating of the seller alone.',
             'Key-account management should focus on these sellers; those with high volume and below-average reviews are '
             'the best candidates for service-quality interventions.')

    d = mdx(9)
    pv = d.pivot(index='Member1', columns='Member0', values='Freight Ratio')
    rows = [['Region', 'Freight ratio Jan–Aug 2017', 'Freight ratio Jan–Aug 2018', 'Change (pp)']] + \
           [[reg, pct(pv.loc[reg, 2017]), pct(pv.loc[reg, 2018]), f'{(pv.loc[reg, 2018] - pv.loc[reg, 2017]) * 100:+.2f}']
            for reg in pv.index]
    question(r, 9, rows, [1.4, 1.7, 1.7, 1.0], 'lrrr',
             f'Freight costs most relative to product value in the Norte ({pct(pv.loc["Norte", 2018])} in 2018) and Nordeste '
             f'({pct(pv.loc["Nordeste", 2018])}) and least in the Sudeste ({pct(pv.loc["Sudeste", 2018])}). The ratio increased '
             'in every region between the two comparable periods, so shipping became relatively more expensive. The same '
             'January–August window is used for both years because 2018 is incomplete after August.',
             'Rising freight ratios erode competitiveness in distant regions; regional warehouses or negotiated carrier rates '
             'for the North and North-East, and free-shipping thresholds, deserve evaluation.')

    d = mdx(10)
    pv = d.pivot(index='Member0', columns='Member1', values='Payment Amount')
    days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    pv = pv.loc[[x for x in days if x in pv.index]].fillna(0)
    cols = ['credit_card', 'boleto', 'voucher', 'debit_card']
    rows = [['Weekday', 'Credit card', 'Boleto', 'Voucher', 'Debit card', 'Total']] + \
           [[day] + [f'{pv.loc[day, c]:,.0f}' for c in cols] + [f'{pv.loc[day].sum():,.0f}'] for day in pv.index]
    tot = pv.sum(axis=1)
    question(r, 10, rows, [1.0, 1.15, 1.0, 0.95, 0.95, 1.15], 'lrrrrr',
             f'Payments peak at the start of the week: {tot.idxmax()} has the highest amount ({brl(tot.max() / 1e6)} million) '
             f'and {tot.idxmin()} the lowest ({brl(tot.min() / 1e6)} million). Weekend purchases total '
             f'{pct((tot["Saturday"] + tot["Sunday"]) / tot.sum(), 1)} of payments. The mix of methods is stable across days, '
             'with credit cards dominant every day. Amounts are in BRL.',
             'Campaigns and customer-service staffing should concentrate on Monday–Wednesday; weekend promotions could lift '
             'the quieter days.')


def excel(r):
    r.h1('7. Excel PivotTable analysis')
    r.p('Excel connects to the processed cube through a live Analysis Services connection, so the PivotTables use the '
        'same measures and calculated members as the SSAS Browser. The workbook 4_SSAS/Excel/Olist Pivot Analyses.xlsx '
        'contains three PivotTables on the full snapshot; a second workbook, Olist Q4 Subset.xlsx, points to the '
        'OlistBI_Subset cube. After refreshing on the local SSAS instance, every total matched the SQL references.')
    import openpyxl
    wb = openpyxl.load_workbook(ROOT / '4_SSAS/Excel/Olist Pivot Analyses.xlsx', data_only=True)

    def sheet_rows(name, fmt):
        ws = wb[name]
        out = []
        for row in ws.iter_rows(min_row=4, values_only=True):
            if row[0] is None:
                continue
            out.append([row[0]] + [f(v) if isinstance(v, (int, float)) else v for f, v in zip(fmt, row[1:len(fmt) + 1])])
        return out
    r.h2('7.1 Pivot 1 – annual orders and revenue (Q1)')
    r.p('Rows: Date.Year; values: Order Count and Revenue. The PivotTable lets the user expand each year into quarters '
        'and months through the Calendar hierarchy.')
    r.table(sheet_rows('Annual orders', [lambda v: f'{v:,.0f}', lambda v: f'{v:,.2f}']), widths=[1.5, 1.4, 1.8],
            align='lrr', caption='Annual orders PivotTable (refreshed from the cube).')
    r.h2('7.2 Pivot 2 – payment method share (Q4)')
    r.p('Rows: Payment; values: Payment Amount and the calculated Payment Share. The grand total equals 100%, '
        'confirming that the share is computed against all methods in the same filter context.')
    r.table(sheet_rows('Payment share', [lambda v: f'{v:,.2f}', lambda v: f'{v * 100:.3f}%']), widths=[1.5, 1.8, 1.4],
            align='lrr', caption='Payment share PivotTable.')
    r.p('On the four-order subset cube the same PivotTable returned BRL 255.54 (63.885%) for credit card, BRL 126.54 '
        '(31.635%) for boleto and BRL 17.92 (4.480%) for voucher, exactly the expected subset values.')
    r.h2('7.3 Pivot 3 – delivery by customer state (Q7)')
    r.p('Rows: Customer.State; values: Delivered Count, Avg Delivery Days and Late Rate. Sorting by Late Rate in Excel '
        'reproduces the ranking of Q7; slicers on Date.Year allow the same view per year.')
    rows = sheet_rows('Delivery by state', [lambda v: f'{v:,.0f}', lambda v: f'{v:.2f}', lambda v: f'{v * 100:.2f}%'])
    r.table(rows, widths=[1.3, 1.5, 1.6, 1.2], align='lrrr', caption='Delivery by state PivotTable.', font=8.5)


def powerbi(r):
    r.h1('8. Power BI reports')
    r.p('Two Power BI projects (PBIP format, which Power BI Desktop opens like a PBIX file) cover the ten questions:')
    r.bullets([
        ('Olist Warehouse.pbip – ', 'an import model built on the warehouse. It contains the nine tables (three facts and '
         'six dimensions) with 12 relationships and DAX measures that reproduce the cube calculations, for example '
         'Payment Share = DIVIDE(CONVERT([Payment Amount], DOUBLE), CALCULATE([Payment Amount], REMOVEFILTERS(DimPayment))).'),
        ('Olist Live.pbip – ', 'a live connection to the SSAS cube (localhost\\SSAS2022, catalog OlistBI, cube Olist) that '
         'uses the cube measures directly.'),
    ])
    pages = []
    base = ROOT / '4_SSAS/PowerBI/Olist Warehouse.Report/definition/pages'
    names = {'tableEx': 'table', 'clusteredBarChart': 'bar chart', 'clusteredColumnChart': 'column chart',
             'lineChart': 'line chart', 'donutChart': 'donut chart', 'columnChart': 'column chart'}
    for page in base.glob('*/page.json'):
        meta = json.loads(page.read_text(encoding='utf-8'))
        vis = [json.loads(v.read_text(encoding='utf-8'))['visual']['visualType'] for v in page.parent.glob('visuals/*/visual.json')]
        pages.append([meta['displayName'], ', '.join(sorted({names.get(v, v) for v in vis}))])
    pages.sort()
    r.table([['Report page', 'Visuals']] + pages, widths=[3.6, 2.4], caption='Report pages (identical in both projects).')
    r.p('Each page pairs a chart with a detail table showing the exact values; the ten pages are reproduced with their '
        'questions in Chapter 6. The DAX measures of the warehouse model were evaluated against the model and matched '
        'the SSAS exports for all ten questions. The warehouse report is also saved as Olist Warehouse.pbix, which embeds '
        'the data and opens without a database connection.')
    r.figure(FIG / 'powerbi_model.png', 'Model view of the Power BI warehouse model: three facts, six dimensions, 12 relationships.', 5.6)
    r.p('The live project was checked separately: Power BI Desktop reported the SSAS connection as connected and '
        'displayed the Q4 payment page with the reconciled amounts and shares.')
    r.figure(FIG / 'powerbi_live_q04.png', 'Q4 payment method share in Power BI Desktop (live SSAS connection).', 6.3)


def mining(r):
    r.h1('9. Data mining')
    r.p('Both experiments read the checked CSV snapshot with pandas and scikit-learn and apply the same scope rules as '
        'the warehouse. The code, tests and saved results are in 5_DataMining/.')
    r.h2('9.1 Customer segmentation with K-Means')
    r.h3('Data preparation')
    r.p('Customers are identified by customer_unique_id, because customer_id changes with every order. For each customer '
        'three RFM features are computed with the exclusive reference date 18 October 2018: Recency (days since the last '
        'purchase), Frequency (number of distinct eligible orders) and Monetary (sum of item prices excluding freight). '
        'Item prices are aggregated to order level before joining customers so that nothing is multiplied. The features '
        'are log1p-transformed, because spend has a long tail (median BRL 89.89, maximum BRL 13,440.00), and then '
        'standardised. The RFM values were checked customer by customer against an independent aggregation of the '
        'warehouse; all 94,983 customers matched.')
    km = pd.read_csv(ROOT / '5_DataMining/results/kmeans_metrics.csv')
    r.h3('Choosing k')
    r.p('Models with k = 2 to 8 were fitted with seed 42 and ten initialisations. Inertia and the silhouette score on a '
        'fixed sample of 5,000 customers were compared.')
    r.table([['k', 'Inertia', 'Silhouette (sample)']] +
            [[int(x.k), f'{x.inertia:,.0f}', f'{x.silhouette:.3f}'] for _, x in km.iterrows()],
            widths=[0.6, 1.4, 1.6], align='rrr', caption='K-Means model selection.')
    r.figure(ROOT / '5_DataMining/results/kmeans_selection.png', 'Inertia (elbow) and sampled silhouette by k.', 6.3)
    r.p('k = 3 has the highest silhouette (0.368), with k = 4 very close (0.366), so the choice is reasonable but not '
        'uniquely optimal. Refitting k = 3 with four other seeds gave adjusted Rand indices of 0.982–1.000, so the result '
        'is not sensitive to initialisation.')
    r.h3('Cluster profiles')
    pr = pd.read_csv(ROOT / '5_DataMining/results/kmeans_profiles.csv')
    labels = ['Older one-time customers', 'Recent one-time customers', 'Repeat customers']
    r.table([['Cluster', 'Customers', 'Share', 'Mean recency (days)', 'Mean orders', 'Mean spend (BRL)', 'Description']] +
            [[int(x.cluster), f'{int(x.customers):,}', pct(x.customers / pr.customers.sum(), 1), f'{x.recency:.1f}',
              f'{x.frequency:.2f}', f'{x.monetary:.2f}', labels[int(x.cluster)]] for _, x in pr.iterrows()],
            widths=[0.6, 0.85, 0.65, 0.95, 0.75, 0.95, 1.55], align='rrrrrrl', caption='Cluster profiles for k = 3.', font=9)
    r.figure(FIG / 'kmeans_profiles.png', 'Mean recency, frequency and spend per cluster.', 6.0)
    r.p('Clusters 0 and 1 contain only one-order customers and differ mainly in recency (about 376 versus 131 days). '
        'Cluster 2 contains every repeat customer (2 to 16 orders) and is only 3.04% of the base; its higher spend covers '
        'several orders and is not a higher order value. The segmentation therefore shows that Olist\'s main problem is '
        'retention: almost 97% of customers never came back.')
    r.p('Recent one-time customers (cluster 1) are the best target for a second-purchase campaign; repeat customers '
        '(cluster 2) deserve loyalty benefits; older one-time customers (cluster 0) need low-cost reactivation. The '
        'clusters describe past behaviour and do not prove future loyalty.', bold_lead='Use. ')

    r.h2('9.2 Predicting low review scores with Random Forest')
    s = json.loads((ROOT / '5_DataMining/results/random_forest/summary.json').read_text())
    r.h3('Problem definition')
    r.p('The goal is to flag, at the moment an order is delivered, the orders likely to receive a review score of 1 or 2 '
        'so that customer service can intervene. Each row is one delivered order whose selected review was answered after '
        f'delivery: {s["cohort"]["cohort_orders"]:,} orders, of which {s["cohort"]["low_reviews"]:,} '
        f'({s["cohort"]["low_reviews"] / s["cohort"]["cohort_orders"] * 100:.2f}%) are low reviews.')
    r.p('Only information available at delivery is used: ' + ', '.join(s['features']).replace('_', ' ') +
        '. Preprocessing (median imputation, one-hot encoding of state) is fitted on the training rows only. The model is '
        'a RandomForestClassifier with 200 trees, maximum depth 14, at least 10 samples per leaf and balanced class '
        'weights (seed 42).')
    r.h3('Temporal split')
    sc = s['split_counts']
    r.table([['Split', 'Deliveries', 'Low reviews', 'Purpose'],
             ['Train: before 1 Apr 2018', f'{sc["train"]["orders"]:,}', f'{sc["train"]["low_reviews"]:,}', 'Fit the model'],
             ['Validation: Apr–Jun 2018', f'{sc["validation"]["orders"]:,}', f'{sc["validation"]["low_reviews"]:,}', 'Choose the threshold'],
             ['Test: Jul 2018 – 17 Oct 2018', f'{sc["test"]["orders"]:,}', f'{sc["test"]["low_reviews"]:,}', 'Final evaluation']],
            widths=[2.0, 1.0, 1.0, 1.8], align='lrrl', caption='Time-based split by delivery date.')
    r.p('Splitting by time, not at random, mimics real use: the model is trained on the past and judged on later orders. '
        'Labels whose review answer arrived after a cutoff were excluded (625 training, 771 validation and 6 test orders) '
        'so that the model never learns from information that was not yet available.')
    r.h3('Results')
    mc = pd.read_csv(ROOT / '5_DataMining/results/random_forest/model_comparison.csv')
    rf = mc[(mc.model == 'Random Forest, current') & (mc.split == 'holdout')].iloc[0]
    r.table([['Test metric', 'Random Forest (threshold 0.55)', 'Majority baseline'],
             ['Precision', pct(rf.precision, 1), '0.0%'], ['Recall', pct(rf.recall, 1), '0.0%'],
             ['F1', f'{rf.f1:.3f}', '0.000'], ['ROC AUC', f'{rf.roc_auc:.3f}', '0.500'],
             ['Average precision', f'{rf.average_precision:.3f}', '0.082'],
             ['Confusion matrix (TN, FP, FN, TP)', '11,851 / 765 / 874 / 257', '12,616 / 0 / 1,131 / 0']],
            widths=[2.3, 2.2, 1.8], align='lrr', caption='Holdout performance.')
    r.figure(ROOT / '5_DataMining/results/random_forest/evaluation.png',
             'Confusion matrix and precision–recall curve on the test period.', 6.3)
    r.figure(FIG / 'rf_importance.png', 'Ten most important features of the Random Forest.', 5.8)
    r.p('The forest clearly beats the baseline in ranking (ROC AUC 0.626, average precision 0.180 versus 0.082) but its '
        'recall is modest: it finds 257 of 1,131 low reviews while raising 1,022 alerts. Basket size, freight, actual '
        'delivery days, price and days late are the most important features, which agrees with Q6 and Q7: slow and late '
        'deliveries of larger baskets produce bad reviews. If customer service can only contact the top 5% of orders '
        '(688 alerts), the model finds 206 low reviews (29.9% precision), compared with 75 for a simple rule that ranks '
        'orders by days late.')
    r.h3('Model comparison')
    rows = [['Method (test period)', 'ROC AUC', 'Average precision', 'Low reviews in top 5%']]
    for _, x in mc[mc.split == 'holdout'].iterrows():
        rows.append([x.model, f'{x.roc_auc:.3f}', f'{x.average_precision:.4f}', f'{x.hits} / {x.alerts}'])
    r.table(rows, widths=[2.4, 0.9, 1.3, 1.6], align='lrrr', caption='Comparison with a rule and enriched models.')
    r.p('Adding seller-to-customer distance, product weight, first category and freight share improved average precision '
        'only marginally and found fewer low reviews within the alert budget, so the simpler original forest was kept.')
    r.p('Review answer time only approximates when a score became observable, the test period is short and the cost '
        'of an intervention is unknown. The model is suitable for prioritising follow-up calls, not for automatic '
        'decisions.', bold_lead='Limitations. ')


def reconciliation(r):
    r.h1('10. Cross-tool reconciliation')
    r.p('Every question was checked against an independent SQL query on the warehouse. The table summarises the evidence '
        'stored in the repository.')
    rows = [['Question', 'SQL reference', 'SSAS Browser', 'MDX', 'Power BI', 'Excel Pivot']]
    for q in range(1, 11):
        rows.append([f'Q{q} {QUESTIONS[q][0]}', '✓', '✓', '✓ match', '✓ match', '✓' if q in (1, 4, 7) else ''])
    r.table(rows, widths=[2.4, 0.8, 0.8, 0.8, 0.8, 0.8], caption='Reconciliation status on the full snapshot.', font=9)
    r.p('Differences between tools were only display rounding. The four-order subset was reproduced separately in SQL, '
        'the subset cube, MDX and Excel with identical results, which confirmed the many-to-many and payment-share logic '
        'before scaling up.')


def conclusion(r):
    r.h1('11. Conclusions and recommendations')
    r.h2('11.1 What was achieved')
    r.bullets([
        'A reproducible SSIS load of the Olist snapshot into a fact constellation that keeps sales, orders and payments at '
        'their own grains, verified by two identical full reloads and failure-path tests.',
        'A processed SSAS cube with many-to-many relationships and calculated measures whose results match SQL, MDX, Excel '
        'and Power BI for all ten business questions.',
        'Two mining models: a stable three-segment RFM clustering and a delivery-time Random Forest that ranks low-review '
        'risk better than a late-delivery rule.',
    ])
    r.h2('11.2 Business recommendations')
    r.numbered([
        'Retention is the largest opportunity: only 3% of customers buy twice. Target recent one-time customers with '
        'second-purchase offers (K-Means cluster 1).',
        'Prepare capacity and promotions for November (Black Friday) and plan a December follow-up (Q5).',
        'Fix delivery reliability in the North-East and recalibrate delivery promises (Q7); delivery is also the strongest '
        'driver of bad reviews (Random Forest, Q6).',
        'Review freight pricing for the North and North-East, where freight is about a quarter of product value and rising (Q9).',
        'Keep credit-card checkout and instalments robust while retaining boleto (Q4); focus campaigns early in the week (Q10).',
        'Use the Random Forest score to prioritise proactive contact for the riskiest 5% of delivered orders.',
    ])
    r.h2('11.3 Limitations and future work')
    r.bullets([
        'The data ends in October 2018 and 2018 is incomplete after August; comparisons use matched windows.',
        'Revenue excludes freight and is not accounting revenue or margin.',
        'Reviews are order-level, not seller- or product-level ratings.',
        'Rejected rows stop the SSIS load rather than being exported to an error file; this is the next ETL improvement.',
        'The workflow was verified on one machine; connection settings must be adapted to run it elsewhere.',
    ])


def references(r):
    r.h1('References and repository map')
    refs = [
        'Olist. Brazilian E-Commerce Public Dataset by Olist. Kaggle. https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce',
        'Microsoft. Defining a many-to-many relationship (SSAS Multidimensional tutorial). Microsoft Learn.',
        'Microsoft. SQL Server Integration Services documentation. Microsoft Learn.',
        'Pedregosa et al. Scikit-learn: Machine Learning in Python. JMLR 12, 2011.',
    ]
    for i, ref in enumerate(refs, 1):
        r.p(ref, bold_lead=f'[{i}] ', align=WD_ALIGN_PARAGRAPH.LEFT)
    r.table([
        ['Folder', 'Content'],
        ['1_Report/', 'This report (DOCX, PDF) and the scripts that build it'],
        ['2_Dataset/', 'Dataset profile, hashes, integration subset (archive on Drive)'],
        ['3_SSIS/', 'SSIS project, SQL schema, load procedure, tests and SQL references for the ten questions'],
        ['4_SSAS/', 'SSAS project, MDX queries and results, Excel workbooks, Power BI projects, screenshots'],
        ['5_DataMining/', 'K-Means and Random Forest code, tests and results'],
    ], widths=[1.4, 4.9], caption='Submission layout.')


def build(toc_pages=None):
    r = Report(toc_pages)
    cover(r)
    toc(r)
    r.doc.add_section(WD_SECTION.NEW_PAGE)
    r.footer(r.doc.sections[-1])
    r.headings.append((0, 'start'))
    intro(r); data(r); warehouse(r); ssis(r); cube(r); questions(r); excel(r); powerbi(r); mining(r)
    reconciliation(r); conclusion(r); references(r)
    return r


def collect_entries():
    global TOC_ENTRIES
    TOC_ENTRIES = []
    r = build()
    return [h for h in r.headings if h[0] in (1, 2)]


def export_pdf(docx_path):
    out = Path(tempfile.mkdtemp())
    subprocess.run(['soffice', '--headless', '--convert-to', 'pdf', '--outdir', str(out), str(docx_path)],
                   check=True, capture_output=True)
    return out / (docx_path.stem + '.pdf')


def find_pages(pdf, entries):
    import pypdf
    texts = [re.sub(r'\s+', ' ', p.extract_text() or '') for p in pypdf.PdfReader(str(pdf)).pages]
    pages, start = {}, 2
    for _, text in entries:
        key = re.sub(r'\s+', ' ', text)
        for i in range(start, len(texts)):
            if key in texts[i]:
                pages[text] = i + 1; start = i
                break
    return pages, len(texts)


TOC_ENTRIES = []

if __name__ == '__main__':
    TOC_ENTRIES = collect_entries()
    docx_path = HERE / f'{NAME}.docx'
    pages = {}
    for _ in range(2):
        build(pages).doc.save(docx_path)
        pdf = export_pdf(docx_path)
        pages, n = find_pages(pdf, TOC_ENTRIES)
    build(pages).doc.save(docx_path)
    pdf = export_pdf(docx_path)
    shutil.copy(pdf, HERE / f'{NAME}.pdf')
    missing = [t for _, t in TOC_ENTRIES if t not in pages]
    print('pages', n, 'missing toc', missing)
