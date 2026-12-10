"""Generate the latest PD2WS spot banner for QRZ."""
import json
import os
import re
from io import BytesIO
import subprocess
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image, ImageDraw

from render import font

PAGES = "https://bwforsten-collab.github.io/pd2ws-qrz-propagatie"
FEED = "https://retrieve.pskreporter.info/query?senderCallsign=PD2WS&flowStartSeconds=-21600&rronly=1"
OUTPUT = Path("public")
MINT = "#70efbb"
INK = "#e6eef3"
MUTED = "#b4cad7"


def fetch(url):
    return subprocess.check_output(["curl", "-fsSL", "--max-time", "20", url])


def latest_spot():
    reports = ElementTree.fromstring(fetch(FEED))
    if reports.tag != "receptionReports" or reports.find("lastSequenceNumber") is None:
        raise ValueError("Unexpected PSK Reporter response")
    spots = []
    for row in reports.findall("receptionReport"):
        if row.get("senderCallsign", "").upper() != "PD2WS":
            continue
        try:
            timestamp = int(row.get("flowStartSeconds", ""))
            frequency = int(row.get("frequency", ""))
        except ValueError:
            continue
        if timestamp > 0 and frequency > 0:
            spots.append({
                "timestamp": timestamp,
                "frequency": frequency,
                "mode": row.get("mode", "")[:10],
                "receiver": row.get("receiverCallsign", "Unknown")[:24],
            })
    return max(spots, key=lambda spot: spot["timestamp"], default=None)


def hamalert_spot(url):
    with Image.open(BytesIO(fetch(url))) as widget:
        if widget.size != (400, 150):
            raise ValueError("Unexpected HamAlert widget dimensions")
        crop = widget.crop((50, 0, 400, 150)).resize((1050, 450), Image.Resampling.LANCZOS)
        png = BytesIO()
        crop.save(png, format="PNG")
    output = subprocess.check_output(
        ["tesseract", "stdin", "stdout", "--psm", "6"], input=png.getvalue()
    ).decode()
    reading = re.search(r"([0-9]+[.,][0-9]+)\s*MHz\s*\(([A-Z0-9+/-]+)\)", output, re.I)
    timestamp = re.search(r"last spotted on\s+(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2}:\d{2})Z", output, re.I)
    reporter = re.search(r"\bby\s+([A-Z0-9/-]+)\s+via\b", output, re.I)
    if not (reading and timestamp and reporter):
        if re.search(r"\b(?:no spots?|not spotted|never spotted)\b", output, re.I):
            return None
        raise ValueError("The HamAlert widget could not be read reliably")
    time = datetime.fromisoformat(f"{timestamp[1]}T{timestamp[2]}+00:00")
    return {
        "timestamp": int(time.timestamp()),
        "frequency": int(Decimal(reading[1].replace(",", ".")) * 1_000_000),
        "mode": reading[2].upper(),
        "receiver": reporter[1].upper(),
    }


def previous_spot():
    try:
        return json.loads(fetch(f"{PAGES}/laatste-spot.json"))
    except (subprocess.CalledProcessError, ValueError):
        return None


def render_spot(spot, now, available, source="PSK Reporter"):
    image = Image.new("RGB", (1108, 156), "#0e1924")
    draw = ImageDraw.Draw(image)
    for inset, color in enumerate(("#697582", "#b4c0ca", "#fff", "#e0e8ef",
                                    "#8896a3", "#f4f8fc", "#a9b5c1")):
        draw.rounded_rectangle((inset, inset, 1107-inset, 155-inset),
                               radius=16-inset, fill=color)
    draw.rounded_rectangle((7, 7, 1100, 148), radius=9, fill="#0e1924", outline="#334455")
    draw.text((33, 55), "Latest Spot", font=font(23, "DejaVuSans-Bold"), fill=MINT, anchor="lm")
    draw.text((33, 99), "PD2WS", font=font(44, "DejaVuSans-Bold"), fill=MINT, anchor="lm")
    if spot and available and now - spot["timestamp"] < 30 * 60:
        frequency = f'{Decimal(spot["frequency"]) / 1_000_000:.4f} MHz'
        frequency_font = font(47, "DejaVuSansMono-Bold")
        mode_font = font(17, "DejaVuSansMono-Bold")
        mode = spot["mode"]
        gap = 12 if mode else 0
        total_width = draw.textlength(frequency, font=frequency_font) + gap + draw.textlength(mode, font=mode_font)
        left = (1108 - total_width) / 2
        draw.text((left, 65), frequency, font=frequency_font, fill=INK, anchor="lm")
        draw.text((left + draw.textlength(frequency, font=frequency_font) + gap, 65),
                  mode, font=mode_font, fill=MINT, anchor="lm")
        draw.text((554, 109), f'Received by {spot["receiver"]}', font=font(17), fill=MUTED, anchor="mm")
    else:
        status = "OFF AIR" if available else "FEED UNAVAILABLE"
        draw.text((554, 72), status, font=font(45, "DejaVuSansMono-Bold"), fill="#f0bb78", anchor="mm")
        if available:
            draw.text((554, 111), "No spot in the last 30 minutes", font=font(16), fill=MUTED, anchor="mm")
    stamp = (datetime.fromtimestamp(spot["timestamp"], timezone.utc).strftime("%d %b %Y · %H:%M:%S UTC")
             if spot else "No recorded spot")
    draw.text((1076, 62), stamp, font=font(14, "DejaVuSansMono"), fill=MUTED, anchor="rm")
    draw.text((1076, 93), f"Source: {source}", font=font(16), fill=MINT, anchor="rm")
    return image


def main():
    cached = previous_spot()
    widget_url = os.environ.get("HAMALERT_WIDGET_URL")
    source = "HamAlert" if widget_url else "PSK Reporter"
    try:
        fresh = hamalert_spot(widget_url) if widget_url else latest_spot()
        available = True
    except (OSError, subprocess.CalledProcessError, ElementTree.ParseError, ValueError):
        print(f"{source} unavailable or unreadable")
        fresh = None
        available = False
    spot = max((item for item in (cached, fresh) if item), key=lambda item: item["timestamp"], default=None)
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "laatste-spot.json").write_text(json.dumps(spot) + "\n")
    render_spot(spot, datetime.now(timezone.utc).timestamp(), available, source).save(
        OUTPUT / "laatste-spot.png", optimize=True
    )


if __name__ == "__main__":
    main()
