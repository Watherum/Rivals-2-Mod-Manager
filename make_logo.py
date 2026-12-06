"""Makes the program's pictures from a logo picture (needs Pillow; run once, the results are kept in this folder):
       python make_logo.py <wide logo.png> [<picture for the icon.png>] [--crop L,T,R,B] [--mend X,Y]
       the program's own pictures were made with:  python make_logo.py roa2_logo_wide.png --crop 0.71,0,1,1 --mend 0.31,0.3
   logo.png  = the logo shown at the top of the window (transparent, 60 pixels high)
   icon.ico  = the icon of the window and of the exe (the logo fitted into a square; a second picture replaces it there;
               --crop keeps only a part of it, given as fractions of the trimmed picture: left,top,right,bottom;
               --mend repairs the left part of that crop (up to fraction X of its width), where the name banner of the Rivals 2 logo covers the "II":
               the rows from fraction Y down to the middle repeat row Y, then the lower half becomes the mirrored upper half)"""
import os, sys
from PIL import Image
H = os.path.dirname(os.path.abspath(__file__)); LOGO_H = 60

def trimmed(path):
    im = Image.open(path).convert("RGBA"); return im.crop(im.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox())

def square(im):
    n = max(im.size); sq = Image.new("RGBA", (n, n), (0, 0, 0, 0)); sq.paste(im, ((n - im.width) // 2, (n - im.height) // 2)); return sq

def main():
    args = sys.argv[1:]; crop = mend = None
    if "--mend" in args: i = args.index("--mend"); mend = [float(v) for v in args[i + 1].split(",")]; del args[i:i + 2]
    if "--crop" in args: i = args.index("--crop"); crop = [float(v) for v in args[i + 1].split(",")]; del args[i:i + 2]
    if not args: sys.exit(__doc__)
    wide = trimmed(args[0])
    wide.resize((round(wide.width * LOGO_H / wide.height), LOGO_H), Image.LANCZOS).save(os.path.join(H, "logo.png"), optimize=True)
    pic = trimmed(args[1]) if len(args) > 1 else wide
    if crop:
        l, t, r, b = crop; pic = pic.crop((round(l * pic.width), round(t * pic.height), round(r * pic.width), round(b * pic.height)))
        pic = pic.crop(pic.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox())
    if mend:
        x, y0, mid = round(mend[0] * pic.width), round(mend[1] * pic.height), pic.height // 2
        pic.paste(pic.crop((0, y0, x, y0 + 1)).resize((x, mid - y0), Image.NEAREST), (0, y0))
        pic.paste(pic.crop((0, 0, x, mid)).transpose(Image.FLIP_TOP_BOTTOM), (0, pic.height - mid))
    sq = square(pic)
    sizes = [256, 128, 64, 48, 40, 32, 24, 20, 16]
    big = sq.resize((256, 256), Image.LANCZOS)
    big.save(os.path.join(H, "icon.ico"), sizes=[(s, s) for s in sizes], append_images=[sq.resize((s, s), Image.LANCZOS) for s in sizes[1:]])
    print("logo.png %dx%d, icon.ico %s" % (round(wide.width * LOGO_H / wide.height), LOGO_H, sizes))

if __name__ == "__main__": main()
