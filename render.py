"""Generate the QRZ banner from the public HamQSL feed."""
import argparse
from pathlib import Path
import subprocess
from xml.etree import ElementTree

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent
WIDTH, HEIGHT = 1108, 297
FEED = "https://www.hamqsl.com/solarxml.php"
COLORS = {
    "Good": ("GOED", "#79f64c", "#083614"),
    "Fair": ("MATIG", "#ffd16a", "#42310e"),
    "Poor": ("SLECHT", "#ec9864", "#431c0d"),
}
BANDS = [("12m-10m", "10–12m"), ("17m-15m", "15–17m"),
         ("30m-20m", "20–30m"), ("80m-40m", "40–80m")]


def font(size, face="DejaVuSans"):
    return ImageFont.truetype(f"{face}.ttf", size)


def generate(xml, output):
    data = ElementTree.fromstring(xml).find("solardata")
    if data is None or any(not data.findtext(key, "").strip()
                           for key in ("updated", "solarflux", "aindex", "kindex", "sunspots", "geomagfield")):
        raise ValueError("HamQSL returned incomplete solar data")
    bands = {entry.get("name"): entry.text.strip()
             for entry in data.findall("calculatedconditions/band")
             if entry.get("time") == "day" and entry.text}
    if not all(name in bands for name, _ in BANDS):
        raise ValueError("HamQSL returned incomplete band data")

    frame = Image.new("RGB", (WIDTH, HEIGHT), "#0e1924")
    edge = ImageDraw.Draw(frame)
    for inset, color in enumerate(("#415264", "#a4b4c3", "#f7fbff", "#fff",
                                    "#acbac9", "#657889", "#dce4ec", "#f1f6fc")):
        edge.rounded_rectangle((inset, inset, WIDTH-1-inset, HEIGHT-1-inset),
                               radius=14-inset, fill=color)
    earth = ImageOps.fit(Image.open(ROOT / "assets/earth.jpg").convert("RGB"),
                        (WIDTH-16, HEIGHT-16))
    mask = Image.new("L", earth.size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, earth.width-1, earth.height-1), radius=7, fill=255)
    frame.paste(earth, (8, 8), mask)
    draw = ImageDraw.Draw(frame)
    for left, right in ((18, 211), (908, 1090)):
        draw.rounded_rectangle((left, 18, right, 252), radius=6, fill="#071720", outline="#28414c")
    draw.text((30, 30), "HF-PROPAGATIE", font=font(19, "DejaVuSans-Bold"), fill="#87edbf")
    draw.text((30, 59), "Bandverwachting · dag", font=font(13), fill="#a5bec8")
    draw.text((229, 27), "OVER THE AIR", font=font(12, "DejaVuSansMono"), fill="#e1f4ff",
              stroke_width=1, stroke_fill="#142027")
    for row, (name, label) in enumerate(BANDS):
        y = 81 + row * 41
        condition, bg, fg = COLORS.get(bands[name], ("ONBEKEND", "#314954", "#e7f2f6"))
        draw.text((30, y+15), label, font=font(15, "DejaVuSansMono"), fill="#e0edf3", anchor="lm")
        draw.rounded_rectangle((98, y, 198, y+31), radius=3, fill=bg)
        draw.text((107, y+15), condition, font=font(15, "DejaVuSans-Bold"), fill=fg, anchor="lm")

    draw.text((920, 30), "ZON & RUIMTEWEER", font=font(15, "DejaVuSans-Bold"), fill="#f3d37e")
    sun = (940, 119)
    draw.ellipse((sun[0]-11, sun[1]-11, sun[0]+11, sun[1]+11), fill="#f3be48")
    for x, y in ((-1,-1), (0,-1), (1,-1), (-1,0), (1,0), (-1,1), (0,1), (1,1)):
        draw.line((sun[0]+x*17, sun[1]+y*17, sun[0]+x*23, sun[1]+y*23), fill="#f3d37e", width=2)
    for row, (label, key) in enumerate((("SFI","solarflux"), ("A","aindex"), ("K","kindex"))):
        y = 81 + row * 23
        draw.text((973, y), label, font=font(14, "DejaVuSansMono"), fill="#a2deb0")
        draw.text((1077, y), data.findtext(key).strip(), font=font(14, "DejaVuSansMono"),
                  fill="#e0eced", anchor="rt")
    draw.line((920, 165, 1077, 165), fill="#344b55")
    draw.text((920, 177), "Zonnevlekken", font=font(13), fill="#abc5d0")
    draw.text((1077, 177), data.findtext("sunspots").strip(), font=font(14, "DejaVuSansMono"),
              fill="#f3d37e", anchor="rt")
    draw.text((920, 207), "Geomagnetisch", font=font(12), fill="#94acba")
    draw.text((920, 225), data.findtext("geomagfield").strip(), font=font(13), fill="#c6e5d6")
    draw.rounded_rectangle((8, 256, WIDTH-9, HEIGHT-9), radius=6, fill="#071720")
    draw.rectangle((8, 256, WIDTH-9, 268), fill="#071720")
    draw.text((20, 273), "N0NBH / HAMQSL", font=font(10, "DejaVuSansMono"), fill="#a2dcc3", anchor="lm")
    stamp = "Bron · " + data.findtext("updated").strip()
    draw.text((WIDTH-20, 273), stamp, font=font(10, "DejaVuSansMono"), fill="#a9c5d3", anchor="rm")
    output.parent.mkdir(parents=True, exist_ok=True)
    frame.save(output, optimize=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xml", type=Path, help="optioneel lokaal HamQSL XML-bestand")
    parser.add_argument("--output", type=Path, default=ROOT / "public" / "propagatie.png")
    args = parser.parse_args()
    xml = args.xml.read_bytes() if args.xml else subprocess.check_output(
        ["curl", "-fsSL", "--max-time", "20", "--retry", "2", FEED]
    )
    generate(xml, args.output)
