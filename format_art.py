"""Windows resource IDs shared by the artwork builder and viewer registration."""
FORMAT_ART = {
    "bmp": (101, (".bmp",)),
    "gif": (102, (".gif",)),
    "jpg": (103, (".jpg", ".jpeg", ".jfif")),
    "png": (104, (".png",)),
    "svg": (105, (".svg",)),
    "webp": (106, (".webp",)),
}


def thumbnail_class(resource):
    return f"{{73B4E3D6-8307-418D-BB81-AE2EDB7600{resource:02X}}}"
