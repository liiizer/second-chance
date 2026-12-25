"""Generate deterministic, original OCR probes without using issue attachments."""
from PIL import Image, ImageDraw, ImageFont, ImageOps

TEXT = [
    ("Archive intake report", "Received at the North Reading Room.", "Three index cards remain in review."),
    ("Public records register", "A scan was received on Tuesday.", "Review the parcel before Friday."),
    ("Document review memo", "Store each label with its source.", "Return the original to the desk."),
]
LABELS = ["Reading Room", "Archive Index", "Document Log"]
CODES = ["UTR8EF27Q9", "BKL2NX93V7", "HGK3MA82E4"]
PHONES = ["202 555 0141", "303 555 0167", "415 555 0182"]
SERIALS = ["N9s5Q1SB", "H5S7k2wS", "T8S5cU5r"]
DIGITS = ["481327", "725634", "312945"]


def draw_lines(lines, size, margin=22, ink=18, paper=250, font_size=25, spacing=8):
    image = Image.new("L", size, paper)
    font = ImageFont.load_default(size=font_size)
    ImageDraw.Draw(image).multiline_text((margin, margin), "\n".join(lines), font=font, fill=ink, spacing=spacing)
    return image


def fixture(kind, index):
    if kind == "inverted":
        lines = [LABELS[index]]
        image = draw_lines(lines, (255, 70), ink=215, paper=39, font_size=27)
    elif kind == "faded":
        lines = TEXT[index]
        image = draw_lines(lines, (485, 162), ink=209, paper=225)
        shade = Image.linear_gradient("L").resize(image.size).point(lambda value: 226 + value // 10)
        from PIL import ImageChops
        image = ImageChops.multiply(image, shade)
    elif kind in {"code_line", "phone", "serial", "italic", "tiny"}:
        line = {
            "code_line": CODES[index], "phone": PHONES[index], "serial": SERIALS[index],
            "italic": LABELS[index], "tiny": "PARCEL RECORD",
        }[kind]
        lines = [line]
        image = draw_lines(lines, (260, 54), margin=9, font_size=26)
        if kind == "italic":
            image = image.transform(image.size, Image.Transform.AFFINE, (1, .25, -12, 0, 1, 0), fillcolor=250)
        if kind == "tiny":
            image = image.crop((4 + index, 10 - index, 220 + index, 47 - index))
            image = image.resize((130, 25), Image.Resampling.LANCZOS)
    elif kind == "rotation":
        lines = TEXT[index]
        image = draw_lines(lines, (530, 195), font_size=26)
        image = image.rotate([0, 180, 90][index], expand=True)
    elif kind == "sparse":
        digits = DIGITS[index]
        lines = [" ".join(digits[:3]), " ".join(digits[3:])]
        image = Image.new("L", (480, 300), 250)
        draw = ImageDraw.Draw(image)
        font = ImageFont.load_default(size=23)
        for pos, digit in enumerate(digits):
            draw.text((40 + pos % 3 * 145, 64 + pos // 3 * 130), digit, fill=18, font=font)
    elif kind == "mixed":
        lines = [f"{LABELS[index]} {CODES[index]}"]
        image = Image.new("L", (430, 90), 250)
        draw = ImageDraw.Draw(image)
        draw.text((20, 17), LABELS[index], fill=18, font=ImageFont.load_default(size=29))
        draw.text((277, 32), CODES[index], fill=18, font=ImageFont.load_default(size=11))
    elif kind in {"huge_page", "huge_scan", "huge_dense"}:
        lines = list(TEXT[index])
        if kind == "huge_dense":
            lines.extend(TEXT[(index + 1) % len(TEXT)])
        if kind == "huge_page":
            lines.insert(0, "News from the City Archive")
        side = {"huge_page": 4600, "huge_scan": 5200, "huge_dense": 4900}[kind]
        image = draw_lines(lines, (side, side - index * 180), margin=250, font_size=94, spacing=33)
    else:
        raise ValueError(f"unknown fixture {kind}")
    return ImageOps.grayscale(image), "\n".join(lines)
