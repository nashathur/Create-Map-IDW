# word.py
"""
Word document generation from map data using docxtpl templates.
"""

import os
import io
import re

from .config import cfg, CACHE_DIR, in_notebook_kernel
from .utils import number_to_bulan, dasarian_romawi
from .static import asset_file
from .status import update as status_update
from .narasi import get_full_narration, build_table_data


def _build_table_subdoc(doc, table_data):
    """Create a docxtpl subdocument containing a formatted table.

    Args:
        doc: DocxTemplate instance (needed for new_subdoc).
        table_data: dict with 'columns' and 'rows' from build_table_data().

    Returns:
        Subdoc object to embed in the template context.
    """
    from docx.shared import Pt
    from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    FONT_NAME = 'Times New Roman'
    FONT_SIZE = Pt(12)

    sd = doc.new_subdoc()

    num_cols = len(table_data['columns'])
    num_rows = len(table_data['rows']) + 1  # +1 for header

    table = sd.add_table(rows=num_rows, cols=num_cols)

    # Center the table in the document
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    # Apply borders via XML (subdocuments don't have built-in Word styles)
    tbl = table._tbl
    tblPr = tbl.tblPr if tbl.tblPr is not None else OxmlElement('w:tblPr')
    borders = OxmlElement('w:tblBorders')
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        el = OxmlElement(f'w:{edge}')
        el.set(qn('w:val'), 'single')
        el.set(qn('w:sz'), '4')
        el.set(qn('w:space'), '0')
        el.set(qn('w:color'), '000000')
        borders.append(el)
    tblPr.append(borders)

    # Auto-fit column widths (let Word determine widths automatically)
    tbl_layout = OxmlElement('w:tblLayout')
    tbl_layout.set(qn('w:type'), 'autofit')
    tblPr.append(tbl_layout)

    def _set_paragraph_spacing(paragraph):
        """Set 6pt before and after spacing on a paragraph."""
        paragraph.paragraph_format.space_before = Pt(6)
        paragraph.paragraph_format.space_after = Pt(6)

    # Cell grid built once: table.cell() rescans the table on every call,
    # which is quadratic for long HTH station tables.
    grid = [row.cells for row in table.rows]

    # Cells continuing a vertical merge get no text; the run's top cell holds it.
    merge_top, merge_cont = set(), set()
    for j, start, end in _merge_runs(table_data['rows'], table_data.get('merge_cols', 0)):
        merge_top.add((start, j))
        merge_cont.update((i, j) for i in range(start + 1, end + 1))

    # ---- Header row ----
    for j, col_name in enumerate(table_data['columns']):
        cell = grid[0][j]
        cell.text = ''
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _set_paragraph_spacing(p)
        run = p.add_run(col_name)
        run.bold = True
        run.font.size = FONT_SIZE
        run.font.name = FONT_NAME
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        # Shade header cells grey
        shading = OxmlElement('w:shd')
        shading.set(qn('w:fill'), 'BFBFBF')
        shading.set(qn('w:val'), 'clear')
        cell._tc.get_or_add_tcPr().append(shading)

    # ---- Data rows ----
    for i, row_data in enumerate(table_data['rows']):
        for j, val in enumerate(row_data):
            cell = grid[i + 1][j]
            cell.text = ''
            p = cell.paragraphs[0]
            _set_paragraph_spacing(p)
            # Set w:vMerge directly: cell.merge() recurses per row and hits
            # the recursion limit on runs of ~1000 rows.
            if (i, j) in merge_cont:
                cell._tc.vMerge = 'continue'
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                continue
            if (i, j) in merge_top:
                cell._tc.vMerge = 'restart'
            run = p.add_run(val)
            run.font.size = FONT_SIZE
            run.font.name = FONT_NAME
            if j == 0:
                # Kriteria column: center aligned
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            else:
                # Daerah column: left aligned
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

    return sd


def _merge_runs(rows, merge_cols):
    """Yield (col, first_row, last_row) for runs of equal values to merge.

    A run in column j only spans rows that also share columns 0..j-1, so a
    Kabupaten cell never merges across two Provinsi. Row indices are 0-based
    over data rows (header excluded); single-row runs are skipped.
    """
    for j in range(merge_cols):
        start = 0
        for i in range(1, len(rows) + 1):
            same = (i < len(rows) and rows[i][:j + 1] == rows[start][:j + 1])
            if not same:
                if i - 1 > start:
                    yield j, start, i - 1
                start = i


def _print_fallback(title1, title2, analysis, table_data):
    """Print narration and table to console as a fallback."""
    has_content = analysis or table_data
    if not has_content:
        return

    print("\n" + "=" * 60)
    print(f"  {title1} {title2}")
    print("=" * 60)

    if analysis:
        print(f"\n{analysis}\n")

    if table_data:
        columns = table_data['columns']
        rows = table_data['rows']
        # Compute column widths
        col_widths = [len(c) for c in columns]
        for row in rows:
            for j, val in enumerate(row):
                col_widths[j] = max(col_widths[j], len(val))

        def fmt_row(vals):
            return ' | '.join(v.ljust(col_widths[j]) for j, v in enumerate(vals))

        header = fmt_row(columns)
        print(header)
        print('-+-'.join('-' * w for w in col_widths))
        for row in rows:
            print(fmt_row(row))
        print()


def report_filename(title1, title2):
    """'Laporan Prakiraan Curah Hujan Bulan Oktober Dasarian III 2026.docx'.

    Includes scale and period so runs for different months or dasarian
    don't overwrite each other; strips characters Windows can't store.
    """
    name = ' '.join(f'Laporan {title1} {title2}'.split())
    return re.sub(r'[\\/:*?"<>|]', '', name) + '.docx'


def arrange_word(map_data):
    """Generate a Word document report from map data.

    Args:
        map_data: dict returned by execute(), must contain 'image' (PIL Image)
                  and map metadata (peta, tipe, skala, year, month, etc.).

    Returns:
        str: Output file path on success, None on failure.
    """
    peta = map_data['peta']
    tipe = map_data['tipe']
    skala = map_data['skala']
    year = map_data['year']
    month = map_data['month']

    # Build title and period strings
    title1 = f'{peta} {tipe}'
    if skala == 'Bulanan':
        title2 = f'Bulan {number_to_bulan(month)} {year}'
    else:
        title2 = (f'Bulan {number_to_bulan(month)} '
                   f'Dasarian {dasarian_romawi(map_data["dasarian"])} {year}')

    # Compute narration and table data before any docx work so they
    # are available for the console fallback if Word generation fails.
    # Separate try blocks: a narration failure must not drop the table.
    analysis = None
    table_data = None
    try:
        analysis = get_full_narration(map_data)
    except Exception as e:
        print(f"Warning: narasi generation failed: {e}")
    try:
        table_data = build_table_data(map_data)
    except Exception as e:
        print(f"Warning: table generation failed: {e}")

    try:
        try:
            from docxtpl import DocxTemplate, InlineImage
            import docxcompose  # noqa: F401 – verify dependency is available
        except ImportError:
            import subprocess
            status_update("Installing docxtpl...")
            subprocess.check_call(
                ['pip', 'install', 'docxtpl', 'docxcompose', '-q']
            )
            from docxtpl import DocxTemplate, InlineImage
        from docx.shared import Cm
        from .config import is_colab

        status_update("Generating Word document...")

        desc = f'Peta {title1} {title2}'

        # Convert PIL Image to BytesIO buffer
        image_buffer = io.BytesIO()
        map_data['image'].save(image_buffer, format='PNG')
        image_buffer.seek(0)

        # Load template and build context
        # DocxTemplate reads its file lazily, so hand it the bytes, not a path.
        with asset_file('template_doc.docx') as template_path:
            with open(template_path, 'rb') as template_file:
                template_bytes = io.BytesIO(template_file.read())
        try:
            doc = DocxTemplate(template_bytes)
            doc.init_docx()
        except Exception as exc:
            raise RuntimeError(
                "Packaged asset template_doc.docx is missing or corrupted; "
                "reinstall the create-map-idw package"
            ) from exc

        # Build table for text2 field (if applicable)
        if table_data:
            text2_content = _build_table_subdoc(doc, table_data)
        else:
            text2_content = ''

        context = {
            'title1': f'{title1} {title2}',
            'image1': InlineImage(doc, image_buffer, width=Cm(15)),
            'desc': desc,
            'text1': analysis or '',
            'text2': text2_content,
        }

        # Render and save
        # autoescape: narration contains '<' (e.g. 'Bawah Normal (<85%)'),
        # which unescaped is parsed as XML and silently dropped.
        doc.render(context, autoescape=True)
        output_dir = cfg.output_dir or ('/content' if is_colab() else os.getcwd())
        output_path = os.path.join(output_dir, report_filename(title1, title2))
        doc.save(output_path)

        status_update(f"Word exported: {os.path.basename(output_path)}")
        if in_notebook_kernel():
            try:
                from google.colab import files
                files.download(output_path)
                return output_path
            except ImportError:
                pass
        status_update(f"Word document saved to: {output_path}")

        return output_path

    except Exception as e:
        try:
            from google.genai.errors import ServerError
            if isinstance(e, ServerError):
                print(
                    "Error generating Word document: Gemini API unavailable "
                    "after retries. Try again in a few minutes."
                )
                _print_fallback(title1, title2, analysis, table_data)
                return None
        except ImportError:
            pass
        print(f"Error generating Word document: {e}")
        _print_fallback(title1, title2, analysis, table_data)
        return None

