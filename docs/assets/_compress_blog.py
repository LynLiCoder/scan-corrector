"""Compress GIFs for blog platform upload (target: under 8MB each)."""
from PIL import Image
import os

def compress_gif(input_path, output_path, target_mb=8.0):
    img = Image.open(input_path)
    w, h = img.size
    n = img.n_frames
    orig_mb = os.path.getsize(input_path) / 1024 / 1024
    print(f"\n=== {os.path.basename(input_path)} ===")
    print(f"  Original: {orig_mb:.2f} MB, {w}x{h}, {n} frames")

    # Collect all frames and durations first
    all_frames = []
    all_durations = []
    for i in range(n):
        img.seek(i)
        all_frames.append(img.convert('RGB'))
        all_durations.append(img.info.get('duration', 50))

    # Try progressive compression until under target
    configs = [
        (700, 128),  # width, colors
        (640, 96),
        (560, 96),
        (480, 64),
        (400, 64),
    ]

    for new_w, n_colors in configs:
        new_h = int(h * new_w / w)
        new_h = new_h - (new_h % 2)

        frames = []
        for f in all_frames:
            frame = f.resize((new_w, new_h), Image.LANCZOS)
            frame = frame.quantize(colors=n_colors, method=Image.Quantize.MEDIANCUT)
            frames.append(frame)

        frames[0].save(
            output_path,
            save_all=True,
            append_images=frames[1:],
            duration=all_durations,
            loop=0,
            optimize=True,
            disposal=2,
        )

        out_mb = os.path.getsize(output_path) / 1024 / 1024
        print(f"  Try {new_w}x{new_h}/{n_colors}c: {out_mb:.2f} MB")

        if out_mb <= target_mb:
            print(f"  OK! Under {target_mb}MB")
            return out_mb

    return os.path.getsize(output_path) / 1024 / 1024

base = r'D:\Trae\scan-corrector\docs\assets'

files = [
    ('software-demo.gif', 'software-demo-blog.gif'),
    ('before-after-comparison.gif', 'before-after-comparison-blog.gif'),
]

for src, dst in files:
    src_path = os.path.join(base, src)
    dst_path = os.path.join(base, dst)
    if os.path.exists(src_path):
        compress_gif(src_path, dst_path)
    else:
        print(f"Skipping {src} - not found")

print("\nDone!")
