"""Create a presentation-ready PDF from the explorer's provisional ward data."""

from io import BytesIO
from xml.sax.saxutils import escape, quoteattr

from pyproj import Transformer
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from shapely import STRtree, transform
from shapely.geometry import box, shape


INK = colors.HexColor("#122E36")
MUTED = colors.HexColor("#49616A")
TEAL = colors.HexColor("#006C60")
MINT = colors.HexColor("#BDEBDB")
PANEL = colors.HexColor("#EAF4EF")
RULE = colors.HexColor("#D5E2DF")
WHITE = colors.white
WIDTH = A4[0] - 88
MAP_HEIGHT = 156
PROJECTION = Transformer.from_crs(4326, 32643, always_xy=True)
BOUNDARY_SOURCE = "https://bharatlas.com/view/wards_bengaluru_gba"
LANDSAT_SOURCE = "https://www.usgs.gov/landsat-missions/landsat-collection-2-level-2-science-products"

BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=14, textColor=INK)
META = ParagraphStyle("meta", parent=BODY, fontSize=8.5, leading=12, textColor=MUTED)
LABEL = ParagraphStyle("label", parent=META, fontName="Helvetica-Bold", textColor=TEAL)
SECTION = ParagraphStyle("section", parent=BODY, fontName="Helvetica-Bold", fontSize=14, leading=17)
HEADLINE = ParagraphStyle("headline", parent=SECTION, textColor=WHITE, fontSize=30, leading=33)


def text(canvas, x, y, value, size=10, color=INK, bold=False):
    canvas.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    canvas.setFillColor(color)
    canvas.drawString(x, y, str(value))


def paragraph(value, style=BODY):
    return Paragraph(escape(str(value)), style)


def link(label, url):
    return f'<link href={quoteattr(url)} color="#006C60">{escape(label)}</link>'


class Masthead(Flowable):
    def __init__(self, ward_label, key, area):
        super().__init__()
        self.width = WIDTH
        name, _, identity = ward_label.rpartition(" · ")
        self.title = paragraph(name or ward_label, HEADLINE)
        _, title_height = self.title.wrap(WIDTH - 48, 150)
        self.height = title_height + 94
        self.metadata = f"{identity}  /  Ward key {key}  /  {area:.2f} km²"

    def draw(self):
        canvas = self.canv
        canvas.setFillColor(INK)
        canvas.roundRect(0, 0, self.width, self.height, 12, stroke=0, fill=1)
        text(canvas, 23, self.height - 26, "TETHYS-AI / BENGALURU FLOOD GIS", 9, MINT, True)
        self.title.drawOn(canvas, 23, 45)
        text(canvas, 23, 30, self.metadata, 10, WHITE)
        text(canvas, 23, 15, "Provisional ward brief  ·  2025 GBA boundaries", 8.5, MINT)


class WardGeometry:
    def __init__(self, features):
        self.polygons = tuple(
            transform(shape(item["geometry"]), PROJECTION.transform, interleaved=False)
            for item in features.values()
        )
        self.by_key = dict(zip(features, self.polygons, strict=True))
        self.index = STRtree(self.polygons)
        limits = [polygon.bounds for polygon in self.polygons]
        self.bounds = (min(a[0] for a in limits), min(a[1] for a in limits),
                       max(a[2] for a in limits), max(a[3] for a in limits))


def draw_geometry(canvas, geometry, project):
    if geometry.geom_type != "Polygon":
        for part in getattr(geometry, "geoms", ()):
            draw_geometry(canvas, part, project)
        return
    path = canvas.beginPath()
    for ring in (geometry.exterior, *geometry.interiors):
        first, *remaining = ring.coords
        path.moveTo(*project(*first[:2]))
        for point in remaining:
            path.lineTo(*project(*point[:2]))
        path.close()
    canvas.drawPath(path, stroke=1, fill=1)


class WardMap(Flowable):
    """Draw a north-up ward map and a citywide locator."""

    def __init__(self, key, geometry, width):
        super().__init__()
        self.width, self.height = width, MAP_HEIGHT
        self.geometry = geometry
        self.ward = geometry.by_key[key]

    def draw(self):
        c = self.canv
        west, south, east, north = self.ward.bounds
        scale = min((self.width - 138) / (east - west), (self.height - 68) / (north - south))
        center_x, center_y = (west + east) / 2, (south + north) / 2
        px, py = self.width / 2 - 19, self.height / 2
        viewport = box(center_x - px / scale, center_y - py / scale,
                       center_x + (self.width - px) / scale, center_y + py / scale)

        def screen(x, y):
            return px + (x - center_x) * scale, py + (y - center_y) * scale

        frame = c.beginPath()
        frame.roundRect(0, 0, self.width, self.height, 9)
        c.setFillColor(colors.HexColor("#ECF2F3"))
        c.drawPath(frame, stroke=0, fill=1)
        c.saveState()
        c.clipPath(frame, stroke=0, fill=0)
        c.setStrokeColor(RULE)
        c.setFillColor(WHITE)
        c.setLineWidth(0.6)
        for index in sorted(self.geometry.index.query(viewport, predicate="intersects")):
            draw_geometry(c, self.geometry.polygons[index], screen)
        c.setStrokeColor(TEAL)
        c.setFillColor(MINT)
        c.setLineWidth(1.6)
        draw_geometry(c, self.ward, screen)
        c.restoreState()

        c.setStrokeColor(INK)
        c.setLineWidth(1)
        x = self.width - 18
        text(c, x - 3, self.height - 19, "N", 8, bold=True)
        c.line(x, self.height - 40, x, self.height - 24)
        c.line(x - 4, self.height - 30, x, self.height - 24)
        c.line(x + 4, self.height - 30, x, self.height - 24)
        distance = next((n for n in (5000, 2000, 1000, 500, 200, 100, 50, 20, 10) if n * scale <= 82), 5)
        c.setFillColor(WHITE)
        c.roundRect(8, 7, 96, 27, 4, stroke=0, fill=1)
        text(c, 14, 20, f"{distance:,} m", 8, bold=True)
        c.line(14, 14, 14 + distance * scale, 14)
        self.locator(c)

    def locator(self, canvas):
        x, y, width, height = self.width - 84, 8, 76, 90
        canvas.setFillColor(WHITE)
        canvas.setStrokeColor(RULE)
        canvas.setLineWidth(0.5)
        canvas.roundRect(x, y, width, height, 5, stroke=1, fill=1)
        west, south, east, north = self.geometry.bounds
        scale = min((width - 16) / (east - west), (height - 26) / (north - south))

        def screen(mx, my):
            return x + width / 2 + (mx - (west + east) / 2) * scale, y + 38 + (my - (south + north) / 2) * scale

        canvas.setStrokeColor(WHITE)
        canvas.setFillColor(RULE)
        canvas.setLineWidth(0.12)
        for polygon in self.geometry.polygons:
            draw_geometry(canvas, polygon.simplify(18, preserve_topology=True), screen)
        canvas.setStrokeColor(TEAL)
        canvas.setFillColor(TEAL)
        point = self.ward.representative_point()
        canvas.circle(*screen(point.x, point.y), 2.8, stroke=0, fill=1)
        text(canvas, x + 8, y + height - 14, "Bengaluru", 8, bold=True)


class CoveragePanel(Flowable):
    def __init__(self, row, width):
        super().__init__()
        self.width, self.height = width, MAP_HEIGHT
        self.row = row

    def draw(self):
        c = self.canv
        c.setFillColor(PANEL)
        c.roundRect(0, 0, self.width, self.height, 9, stroke=0, fill=1)
        text(c, 13, self.height - 16, "DATA COVERAGE", 9, TEAL, True)
        text(c, 12, self.height - 49, self.row["Ward with valid predictors"], 29, INK, True)
        text(c, 13, self.height - 61, "of the ward has valid predictors", 8.2, MUTED)
        measures = (
            ("Within grid extent", "Within predictor extent"),
            ("Valid predictor cells", "Ward with valid predictors"),
            ("Population data", "Ward with population data"),
        )
        for y, (label, field) in zip((75, 54, 33), measures, strict=True):
            value = self.row[field]
            text(c, 13, y, label, 8.8, MUTED)
            c.setFont("Helvetica-Bold", 8.8)
            c.setFillColor(INK)
            c.drawRightString(self.width - 13, y, value)
            available = self.width - 26
            c.setFillColor(RULE)
            c.roundRect(13, y - 13, available, 4, 2, stroke=0, fill=1)
            if value.endswith("%"):
                filled = available * float(value.removesuffix("%")) / 100
                if filled > 0:
                    c.setFillColor(TEAL)
                    c.roundRect(13, y - 13, filled, 4, min(2, filled / 2), stroke=0, fill=1)
        text(c, 13, 8, "Shares use the total ward area.", 8.2, MUTED)


def columns(items, widths, middle=10):
    table = Table([[items[0], "", items[1]]], colWidths=[widths[0], middle, widths[1]])
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    return table


def population_panel(row):
    number = ParagraphStyle("number", parent=SECTION, fontSize=24, leading=30)
    table = Table(
        [[paragraph("2025 RESIDENTIAL POPULATION", LABEL), paragraph("WITHIN VALID PREDICTOR AREA", LABEL)],
         [paragraph(row["Est. population in ward"], number), paragraph(row["Est. population where predictors are valid"], number)]],
        colWidths=[WIDTH / 2] * 2,
    )
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PANEL),
        ("LINEBEFORE", (1, 0), (1, -1), 1, WHITE),
        ("LEFTPADDING", (0, 0), (-1, -1), 14),
        ("TOPPADDING", (0, 0), (-1, 0), 9),
        ("TOPPADDING", (0, 1), (-1, 1), 0),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 7),
    ]))
    return table


def screening_panel(row):
    """Susceptibility, residents and screening values, using the same text as the dashboard."""
    number = ParagraphStyle("screening_number", parent=SECTION, fontSize=15, leading=19)
    fields = (("HIGH-CLASS SHARE", "High-class share of scored area"),
              ("RESIDENTS IN HIGH-CLASS AREAS", "Est. residents in high-class areas"),
              ("SCREENING RANK", "Screening rank"), ("RANK RANGE", "Rank range across weights"))
    small = ParagraphStyle("screening_label", parent=LABEL, fontSize=7, leading=9)
    table = Table([[paragraph(label, small) for label, _ in fields], [paragraph(row[f], number) for _, f in fields]],
                  colWidths=[WIDTH / 4] * 4)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PANEL), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, 0), 6), ("BOTTOMPADDING", (0, 1), (-1, 1), 6),
    ]))
    return table


def historical_metrics(change):
    return (
        ("Comparable area", f"{change['common_valid_fraction_of_ward']:.1%}"),
        ("Mapped former open water", f"{change['mapped_former_open_water_km2']:.3f} km²"),
        ("New mapped built-up", f"{change['new_built_km2']:.3f} km²"),
    )


def build_ward_pdf(rows, evidence_by_ward, features, manifest, evidence_links, historical=None):
    """Render one ward brief per selected ward using the explorer's display values."""
    if not rows:
        raise ValueError("Select a ward to create a report.")
    stream = BytesIO()
    document = SimpleDocTemplate(
        stream, pagesize=A4, leftMargin=38, rightMargin=38, topMargin=30, bottomMargin=43,
        title="TETHYS-AI Bengaluru ward brief", author="TETHYS-AI",
    )
    geometry = WardGeometry(features)
    story = []
    for index, row in enumerate(rows):
        key = row["Ward key"]
        sites = row["Assigned reviewed sites"]
        events = row["Assigned reviewed site-events"]
        site_label = "site" if sites == 1 else "sites"
        event_label = "site-event" if events == 1 else "site-events"
        if index:
            story.append(PageBreak())
        map_width, rail_width = WIDTH - 186, 176
        story.extend([
            Masthead(row["Ward"], key, row["Area (km²)"]),
            Spacer(1, 9),
            paragraph("Ward map and data coverage", SECTION),
            Spacer(1, 7),
            columns((WardMap(key, geometry, map_width), CoveragePanel(row, rail_width)), (map_width, rail_width)),
            Spacer(1, 4),
            paragraph("Teal shows the selected ward. Light outlines show neighbours. "
                      "The inset locates the ward within Bengaluru.", META),
            Spacer(1, 7),
            population_panel(row),
            Spacer(1, 4),
            paragraph("WorldPop estimates on available cells, using fractional area overlap. "
                      "", META),
            Spacer(1, 8),
            paragraph("Provisional susceptibility and screening", SECTION),
            Spacer(1, 4),
            screening_panel(row),
            Spacer(1, 3),
            paragraph("High class is the top 10% of scored ward cells in the city. It is not a flood probability or forecast. "
                      "Residents are people living in those areas, not people expected to be flooded. The rank suggests where "
                      "to look first. Its range shows the effect of other weights. "
                      f'Drain cleaning: {row["Drain-cleaning ranking"].lower()}. Recharge: {row["Recharge ranking"].lower()}.', META),
            Spacer(1, 9),
            paragraph("Reviewed flood evidence", SECTION),
            Spacer(1, 5),
            paragraph(f'{sites} assigned {site_label}  ·  '
                      f'{events} assigned {event_label}  ·  '
                      f'Groundwater: {row["Groundwater evidence"]}', LABEL),
            Spacer(1, 5),
        ])
        entries = evidence_by_ward[key]
        if not entries:
            story.append(paragraph("No reviewed sites in the working inventory intersect this ward."))
        for entry in entries:
            ids = entry["Evidence IDs"].split(", ")
            citations = " · ".join(
                link(evidence_id, evidence_links[evidence_id]) if evidence_id in evidence_links else escape(evidence_id)
                for evidence_id in ids
            )
            name = entry["Site ID"].replace("-", " ").capitalize()
            story.append(paragraph(f'{name} · {entry["Ward assignment"]} · {entry["Event dates"]}'))
            if entry["Ward assignment"] != "Assigned":
                story.append(paragraph(entry["Wards intersecting the reported location"], META))
            story.append(Paragraph(citations, META))
        story.extend([
            paragraph("A site is counted only when it can be assigned to one ward.", META),
            Spacer(1, 6),
        ])
        if historical is not None and key in historical:
            fields = " · ".join(
                f"{escape(label)} {escape(value).replace('km²', 'km<super>2</super>')}"
                for label, value in historical_metrics(historical[key])
            )
            story.extend([
                Paragraph(f'{link("Landsat change", LANDSAT_SOURCE)} · January–March, 1988–1992 and 2023–2025'
                          f' · accuracy review pending<br/>{fields}', META),
                Spacer(1, 6),
            ])
        story.extend([
            paragraph("Sources and versions", LABEL),
            Paragraph(f'{link("GBA 2025 ward boundaries", BOUNDARY_SOURCE)} · '
                      f'{link("WorldPop R2025A v1", "https://doi.org/" + manifest["population_source"]["doi"])}'
                      f' · Predictor stack v0.3 (30 m) · {escape(manifest["version"])} · {escape(manifest["screening_version"])} · Map protocol-v2.1 · CGWB GWRA 2024 (PDF pp. 11, 14, 130) · Flood records 2022–2024', META),
        ])

    def footer(canvas, doc):
        canvas.setStrokeColor(RULE)
        canvas.line(44, 39, A4[0] - 44, 39)
        text(canvas, 44, 24, "TETHYS-AI  /  WARD BRIEF", 8, MUTED, True)
        text(canvas, A4[0] - 51, 24, doc.page, 8, MUTED)

    def pdf_canvas(*args, **kwargs):
        return Canvas(*args, **{**kwargs, "invariant": 1})

    document.build(story, onFirstPage=footer, onLaterPages=footer, canvasmaker=pdf_canvas)
    return stream.getvalue()
