"""Generates the 11tool application icon in every size the FreeDesktop
icon theme spec expects, plus a single 512x512 master. Run once; the
PNGs end up under assets/icons/hicolor/<SIZE>x<SIZE>/apps/."""
from PIL import Image, ImageDraw, ImageFilter
import os, pathlib

OUT_ROOT = pathlib.Path(__file__).parent / "assets" / "icons" / "hicolor"
MASTER_SIZE = 1024
SIZES = [16, 22, 24, 32, 48, 64, 96, 128, 192, 256, 512]


def draw_master():
    S = MASTER_SIZE
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
                                          
    r = int(S * 0.22)
                
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.rounded_rectangle([int(S*0.04), int(S*0.04), S - int(S*0.04), S - int(S*0.04)],
                         radius=r, fill=(76, 123, 227, 120))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=int(S*0.025)))
    img = Image.alpha_composite(img, glow)
    d = ImageDraw.Draw(img)
                                                                           
    base_top = (22, 28, 48)
    base_bot = (6, 9, 18)
    for y in range(int(S*0.08), S - int(S*0.08)):
        t = (y - S*0.08) / (S - 2*S*0.08)
        col = tuple(int(base_top[c] + (base_bot[c] - base_top[c]) * t) for c in range(3))
        d.line([(int(S*0.08), y), (S - int(S*0.08), y)], fill=col + (255,))
                              
    mask = Image.new("L", (S, S), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([int(S*0.08), int(S*0.08), S - int(S*0.08), S - int(S*0.08)],
                         radius=r, fill=255)
    tile = img.copy()
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    img.paste(tile, (0, 0), mask)
    d = ImageDraw.Draw(img)
                         
    hl = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    hd.rounded_rectangle([int(S*0.08), int(S*0.08), S - int(S*0.08), int(S*0.42)],
                         radius=r, fill=(255, 255, 255, 36))
    hl = hl.filter(ImageFilter.GaussianBlur(radius=int(S*0.012)))
    img = Image.alpha_composite(img, hl)
    d = ImageDraw.Draw(img)
                
    d.rounded_rectangle([int(S*0.08), int(S*0.08), S - int(S*0.08), S - int(S*0.08)],
                        radius=r, outline=(188, 206, 236, 150), width=max(2, int(S*0.006)))
                                                                 
                                                                   
    accent1 = (124, 180, 255)
    accent2 = (82, 200, 215)
    bar_w = int(S * 0.11)
    bar_h = int(S * 0.52)
    bar_y = int(S * 0.24)
    gap = int(S * 0.055)
    total_w = bar_w * 2 + gap
    bar_x0 = (S - total_w) // 2
    for i, x0 in enumerate([bar_x0, bar_x0 + bar_w + gap]):
                                  
        for y in range(bar_h):
            t = y / max(1, bar_h - 1)
            col = tuple(int(accent1[c] + (accent2[c] - accent1[c]) * t) for c in range(3))
            d.line([(x0, bar_y + y), (x0 + bar_w, bar_y + y)], fill=col + (255,))
                                                                           
        d.polygon([
            (x0, bar_y),
            (x0 + bar_w, bar_y),
            (x0 + bar_w, bar_y + int(bar_h * 0.18)),
            (x0, bar_y + int(bar_h * 0.36)),
        ], fill=(22, 28, 48, 255))
                          
        d.rectangle([x0 - int(bar_w*0.25), bar_y + bar_h,
                     x0 + bar_w + int(bar_w*0.25), bar_y + bar_h + int(S*0.025)],
                    fill=accent1 + (255,))
                                        
    y0 = int(S * 0.82)
    for i in range(8):
        ax = int(S * 0.20 + i * (S * 0.075))
        d.rectangle([ax, y0, ax + int(S*0.045), y0 + int(S*0.018)],
                    fill=(82, 200, 215, 180 if i % 2 == 0 else 110))
    return img


def main():
    master = draw_master()
    for size in SIZES:
        out_dir = OUT_ROOT / f"{size}x{size}" / "apps"
        out_dir.mkdir(parents=True, exist_ok=True)
        resized = master.resize((size, size), Image.LANCZOS)
        resized.save(out_dir / "11tool.png")
                                                                  
                                       
    master.resize((256, 256), Image.LANCZOS).save(
        pathlib.Path(__file__).parent / "assets" / "11tool.png")
    master.resize((512, 512), Image.LANCZOS).save(
        pathlib.Path(__file__).parent / "assets" / "11tool_512.png")
    print(f"icons written to {OUT_ROOT}")


if __name__ == "__main__":
    main()
