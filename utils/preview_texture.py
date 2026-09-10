from PIL import Image
import argparse

# renders a texture .mem file back into a contact sheet of its frames
# inverse of gen_gif.py: decodes 24-bit GRB words and undoes the vertical/horizontal flips

TEX_WIDTH = 64
LED_COUNT = 52
FRAME_SIZE = TEX_WIDTH * LED_COUNT


def read_frames(mem_path):
    with open(mem_path) as f:
        words = [line.strip() for line in f if line.strip()]

    num_frames = len(words) // FRAME_SIZE
    frames = []

    for frame_idx in range(num_frames):
        frame = Image.new("RGB", (TEX_WIDTH, LED_COUNT))
        base = frame_idx * FRAME_SIZE

        for led_num in range(LED_COUNT):
            for col in range(TEX_WIDTH):
                word = words[base + led_num * TEX_WIDTH + col]
                g, r, b = int(word[0:8], 2), int(word[8:16], 2), int(word[16:24], 2)
                frame.putpixel((col, led_num), (r, g, b))

        frame = frame.transpose(Image.FLIP_TOP_BOTTOM)
        frame = frame.transpose(Image.FLIP_LEFT_RIGHT)
        frames.append(frame)

    return frames


def contact_sheet(frames, cols, scale, gap):
    rows = (len(frames) + cols - 1) // cols
    cell_w, cell_h = TEX_WIDTH * scale, LED_COUNT * scale
    sheet = Image.new(
        "RGB",
        (cols * cell_w + (cols + 1) * gap, rows * cell_h + (rows + 1) * gap),
        (13, 17, 23),
    )

    for i, frame in enumerate(frames):
        x = gap + (i % cols) * (cell_w + gap)
        y = gap + (i // cols) * (cell_h + gap)
        sheet.paste(frame.resize((cell_w, cell_h), Image.Resampling.NEAREST), (x, y))

    return sheet


def main():
    parser = argparse.ArgumentParser(description="Render a texture .mem file as a PNG contact sheet")
    parser.add_argument("input", help="texture .mem file (e.g. src/texture.mem)")
    parser.add_argument("output", help="output PNG path")
    parser.add_argument("--cols", type=int, default=6, help="frames per row")
    parser.add_argument("--scale", type=int, default=4, help="nearest-neighbor upscale factor")
    parser.add_argument("--gap", type=int, default=6, help="pixels between frames")
    args = parser.parse_args()

    frames = read_frames(args.input)
    print(f"Decoded {len(frames)} frames of {TEX_WIDTH}x{LED_COUNT}")

    contact_sheet(frames, args.cols, args.scale, args.gap).save(args.output, optimize=True)
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
