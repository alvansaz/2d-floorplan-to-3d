from PIL import Image, ImageDraw

img = Image.new("RGB", (512, 512), "white")
d = ImageDraw.Draw(img)
d.rectangle((50, 50, 460, 460), outline="black", width=5)
d.line((50, 256, 460, 256), fill="black", width=5)
img.save("sample_floorplan.png")
print("wrote sample_floorplan.png")

