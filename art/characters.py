"""Draws the villagers described in characters.md into static/characters/. Run with: python art/characters.py"""
from pathlib import Path

from draw import png

FRAME = 32  # each pose sits in the middle of a square frame
TOP = 3  # empty rows above it
WIDTH, HEIGHT = 16, 22
CLEAR = "00000000"
SHARED = {
    ".": CLEAR,
    "K": "0e1320ff",  # outline
    "F": "f0c3a0ff",  # skin
    "f": "c98f70ff",  # skin in shadow
    "E": "1b1a28ff",  # eye
    "w": "eef2faff",  # white
    "W": "aebbd3ff",  # white in shadow
    "g": "8d9aa8ff",  # metal
    "G": "566272ff",  # metal in shadow
    "D": "4f3029ff",  # dark leather
    "T": "7e5140ff",  # leather
}
# Each villager's own colours, then the views: one letter per pixel. "right" is drawn facing left and then flipped.
VILLAGERS = {
    "orchestrator": ({
        "o": "2c2547ff", "h": "5fb4e6ff", "a": "3474b4ff", "A": "2a4a86ff", "c": "7fe3f2ff",  # hair, shine
        "e": "2fc4dcff",  # eye
        "L": "4a5a86ff", "l": "323f66ff", "y": "f3e6ccff",  # coat and its trim
        "R": "d8484aff", "r": "96303fff",  # scarf
        "n": "2f5f9cff",  # unlit glass
    }, {
        "front": """
            .....oooooo.....
            ...oohhaaaaoo...
            ..oahhhaaaaaAo..
            .oaahhaaaaaaaAo.
            .oaaaaaaaaaaaAo.
            oaaaccaAaccaaAAo
            oaaaaAaaFAaAaAAo
            .oAaAFAFFFAFAAo.
            .oAaFKKFFKKFaAo.
            .oAAFWKFFKWFAAo.
            ..oAFweFFewFAo..
            ...KfFFFFFFfK...
            ....KRRRRRRK....
            ...KLRRRRrrlK...
            ..KLLKRRrLKllK..
            ..KLKLLyLLLKlK..
            ..KFKLLyLLLKFK..
            ..KKKDDgDDDKgKK.
            ...KLLLyLLlKgK..
            ...KLLLKLLlgnlK.
            ....KDDKKDDKGGK.
            ....KKKKKKKKKK..
        """,
        "left": """
            .....oooooo.....
            ...oohhaaaoo....
            ..oahhhaaaaAoo..
            .oaahhaaaaaaAAo.
            .oaaaaaaaaaaaAo.
            oaaccaaaccaaaAAo
            oaAaaAaaaaaaaAAo
            .oFaFAaaaaAaaAAo
            ..KFKKFaAaaaAAo.
            ..KFKWFFAfaaAAo.
            ..KFewFFFfAAAo..
            ...KFFFFffAKK...
            ....KRRRRrK.....
            ....KRRrLLlK....
            ....KyLlLLllK...
            ....KyLlLlllK...
            ....KyLlFFllK...
            ....KDDKggKDK...
            ....KyLgnnglK...
            ....KLLgnlglK...
            .....KDDGGK.....
            .....KKKKKK.....
        """,
        "right": """
            .....oooooo.....
            ...oohhaaaoo....
            ..oahhhaaaaAoo..
            .oaahhaaaaaaAAo.
            .oaaaaaaaaaaaAo.
            oaaccaaaccaaaAAo
            oaAaaAaaaaaaaAAo
            .oFaFAaaaaAaaAAo
            ..KFKKFaAaaaAAo.
            ..KFKWFFAfaaAAo.
            ..KFewFFFfAAAo..
            ...KFFFFffAKK...
            ....KRRRRrK.....
            ....KRRrLLlK....
            ....KyLlLLllK...
            ....KyLlLlllK...
            ....KyLlFFllK...
            ....KDDKKKKDK...
            ....KyLLlLLlK...
            ....KLLLlLLlK...
            ......KDDDK.....
            ......KKKKK.....
        """,
        "back": """
            .....oooooo.....
            ...oohhaaaaoo...
            ..oahhhaaaaaAo..
            .oaahhaaaaaaaAo.
            .oaaaaaaaaaaaAo.
            oaaaaaaccaaaaAAo
            oaaaaaaaaaaaaAAo
            .oaaaAaaaaAaaAo.
            .oaaAaaAaaaAaAo.
            .oAaAaAAaAaAAAo.
            ..oAAaAAAAaAAo..
            ...ooAAooAAoo...
            ....KRRRRRRK....
            ...KLRrrrrRlK...
            ..KLKLLRrLLKlK..
            ..KLKLLRrLLKlK..
            ..KFKLLLlLLKFK..
            .KgKKDDDDDDKKK..
            ..KgKLLLlLLlK...
            .KlngLLLKLLlK...
            .KGGKDDKKDDK....
            ..KKKKKKKKKK....
        """,
    }),
    "researcher": ({
        "o": "35457eff", "h": "e6f6faff", "a": "a4d3eaff", "A": "6aa3cfff",  # hair
        "G": "35457eff", "c": "5fc6e8ff",  # glasses, pushed up
        "e": "9a5fd6ff",  # eye
        "t": "37a08cff", "d": "23696aff",  # cloak
        "n": "41528cff", "N": "2a365fff",  # tunic
        "p": "f3e6ccff", "P": "bfa98aff",  # star chart
    }, {
        "front": """
            .....oooooo.....
            ...oohhhhhhoo...
            ..ohhhhhhhhaao..
            .ohhhhhhhhhhaao.
            .ohhGccGGccGhao.
            ohhhhhahhhahhaao
            ohhhaFhaFhaFhaao
            ohhaFKKFFKKFahao
            ohhaFWKFFKWFahao
            ohhaFweFFewFahao
            ohhaffFFFFffahao
            ohaAKKffffKKAaao
            ohAKttttttdKAao.
            .oAKtdnnnndtKAo.
            ..KttdnnnpPddK..
            ..KtFFnnppPFdK..
            ..KtdpppPFFDdK..
            ..KtdpPnnnDDdK..
            ..KddnnnnnDDdK..
            ...KKNNNNNNKK...
            ....KDDKKDDK....
            ....KKKKKKKK....
        """,
        "left": """
            .....oooooo.....
            ...oohhhhhoo....
            ..ohhhhhhhhaoo..
            .ohhhhhhhhhhaao.
            .ohGccGGGGGhhao.
            ohhhhhahhhhhhaao
            ohaFhahhhahhhaao
            ..KFKKFahhahhaao
            ..KFKWFahhahhaao
            ..KFewFfahhahaao
            ..KFFFFfahhahaao
            ...KFFffahhahaao
            ....KtttahhahAo.
            ....KndtahhaaAo.
            ..KppndtddaAo...
            ..KPpFFttddKK...
            ...KKndttDdK....
            ....KndtDDDK....
            ....KndtDDDK....
            ....KNNdddKK....
            .....KDDDK......
            .....KKKKK......
        """,
        "right": """
            .....oooooo.....
            ...oohhhhhoo....
            ..ohhhhhhhhaoo..
            .ohhhhhhhhhhaao.
            .ohGccGGGGGhhao.
            ohhhhhahhhhhhaao
            ohaFhahhhahhhaao
            ..KFKKFahhahhaao
            ..KFKWFahhahhaao
            ..KFewFfahhahaao
            ..KFFFFfahhahaao
            ...KFFffahhahaao
            ....KtttahhahAo.
            ....KndtahhaaAo.
            ..KppndtddaAo...
            ..KPpFFttddKK...
            ...KKndtttdK....
            ....KndtttdK....
            ....KndttddK....
            ....KNNdddKK....
            .....KDDDK......
            .....KKKKK......
        """,
        "back": """
            .....oooooo.....
            ...oohhhhhhoo...
            ..ohhhhhhhhaao..
            .ohhhhhhhhhhaao.
            .ohhhhhhhhhhhao.
            ohhhhhhhhhhhhaao
            ohhhahhhhhahhaao
            ohhhahhhhhahhaao
            ohhahhhahhhahaao
            ohhahhhahhhahaao
            ohhahhaahhhahaao
            ohaahhahhhaahaao
            oaahahahhahaaAAo
            .oAahaahhaahAAo.
            ..oAaAahaaAaAo..
            ..KtAAaAaAAAdK..
            ..KttdAAAAdtdK..
            ..KDttttdttddK..
            ..KDDtttdttddK..
            ...KKddddddKK...
            ....KDDKKDDK....
            ....KKKKKKKK....
        """,
    }),
    "carpenter": ({
        "o": "4f2750ff", "h": "ffd0dcff", "a": "f596b4ff", "A": "c25f8eff",  # hair
        "e": "3fb878ff",  # eye
        "p": "f3e6ccff", "P": "cbb698ff",  # shirt and pencil
        "R": "c2473fff", "r": "8a3038ff",  # headband and apron
        "n": "4a5468ff",  # trousers
    }, {
        "front": """
            .....oooooo.....
            ...oohhaaaaoo...
            ..oahhhaaaaaAo..
            .oahhaaaaaaaaAo.
            .oRRRRRRRRRRRRo.
            oarrrrrrrrrrrrAo
            oaaaAaaaAaaaAAAo
            oaaAFAaFFAAFaApo
            oaaAFKKFFKKFAApo
            .oaAFWKFFKWFAAo.
            .oAAFweFFewFAAo.
            .oAKfFFFFFFfKAo.
            ..oaKpffffpKo...
            ..oaApRppRpPK...
            ..oAaRRRRRRpPK..
            ..KoAARRRRRKFK..
            ..KFKRRRRRrKFK..
            ..KKKDDgDDDKTKK.
            ...KRRRRRRrKTKK.
            ...KRrrrrRrGgggK
            ....KTTKKTTKGGGK
            ....KKKKKKKKKKK.
        """,
        "left": """
            .....oooooo.....
            ...oohhaaaoo....
            ..oahhhaaaaAoo..
            .oahhaaaaaaaaAo.
            .oRRRRRRRRRRRRo.
            oarrrrrrrrrrrrRo
            oaAaaAaaaaaaAAro
            .oFAFAaaaaaaAAro
            ..KFKKFappPaAAo.
            ..KFKWFaaaaAAAo.
            ..KFewFfaaaAAAo.
            ...KFFFfKaAAAo..
            ....KppPKooo....
            ....KRppPPK.....
            ....KRrppPrK....
            ....KRrpPPrK....
            ....KRrFFrrK....
            ....KDKTTKDK....
            ...KgggggGrK....
            ...KGGGGGKrK....
            ....KKTTTK......
            .....KKKKK......
        """,
        "right": """
            .....oooooo.....
            ...oohhaaaoo....
            ..oahhhaaaaAoo..
            .oahhaaaaaaaaAo.
            .oRRRRRRRRRRRRo.
            oarrrrrrrrrrrrRo
            oaAaaAaaaaaaAAro
            .oFAFAaaaaaaAAro
            ..KFKKFaaaaAAAo.
            ..KFKWFaaaaAAAo.
            ..KFewFfaaaAAAo.
            ...KFFFfKaAAAo..
            ....KppPaAo.....
            ....KRpaaAo.....
            ....KRraAPrK....
            ....KRrAPPrK....
            ....KRrFFrrK....
            ....KDKKKKDK....
            ....KRRRRrrK....
            ....KRrrrrrK....
            .....KTTTK......
            .....KKKKK......
        """,
        "back": """
            .....oooooo.....
            ...oohhaaaaoo...
            ..oahhhaaaaaAo..
            .oahhaaaaaaaaAo.
            .oRRRRRRRRRRRRo.
            oarrrrrRRrrrrrAo
            oaaaaaRrRaaaaAAo
            opaaaRaRaaaaaAAo
            opaaAaaaaaAaaAAo
            .oaaAaaAaaAaAAo.
            .oAaAaAAaaAaAAo.
            ..ooAAooAAAoAo..
            ...KPppppppPK...
            ...KpPRppRPpK...
            ..KpKpRppRPKpK..
            ..KFKppRRpPKFK..
            ..KFKppRRpPKFK..
            ..KTKDDDDDDKKK..
            ..KTKRnnnnRrK...
            KgggGRnKKnRrK...
            KGGGKTTKKTTK....
            .KKKKKKKKKKK....
        """,
    }),
    "librarian": ({
        "o": "2e1a22ff", "h": "c08a62ff", "a": "8a5539ff", "A": "5f3729ff",  # hair
        "G": "a8406aff", "c": "9fd0e6ff",  # glasses, whose lenses hide her eyes
        "v": "8a62a8ff", "V": "5e4080ff",  # cardigan
        "s": "4a4468ff", "S": "343050ff",  # skirt
        "B": "3f8a66ff", "b": "2a5f4cff", "p": "f3e6ccff",  # book
    }, {
        "front": """
            .....oooooo.....
            ...oohhaaaaoo...
            ..oahhhaaaaaAo..
            .oahhaaaaaaaaAo.
            .oaaaaaaaaaaaAo.
            oaaahhaAaahhaAAo
            oaaAaFFAAaFFAAAo
            oaaAGGGFFGGGAAAo
            oaaAwwcGGwwcAAAo
            oaaAwccFFwccAAAo
            oaaAfGGFFGGfAAAo
            oaaAKfFFFFfKAAAo
            oaaAKvwwwwvKAAAo
            oaAAKvvwwvvKAAAo
            .oAAvBBBBBBvAAo.
            .oAKvBppppBVKAo.
            ..KKFBBBBBBFKK..
            ...KvBBbbBBVK...
            ...KsssssssSK...
            ...KssSssSsSK...
            ....KDDKKDDK....
            ....KKKKKKKK....
        """,
        "left": """
            .....oooooo.....
            ...oohhaaaoo....
            ..oahhhaaaaAoo..
            .oahhaaaaaaaaAo.
            .oaaaaaaaaaaaAo.
            oaahhaaahhaaaAAo
            oaAFaAaaaaaaAAAo
            ..KFGGAAaaaaaAAo
            ..KGwcGGGaaaAAAo
            ..KGccGFfAaaAAAo
            ..KFGGFFfAaaAAAo
            ...KFFffKAaaAAAo
            ....KwwvKAaaAAo.
            ....KwvvKAaaAAo.
            ..KBBBvvvAaAAo..
            ..KBpBvvvAaAo...
            ..KBBFFFvVAo....
            ..KBBBvvVK......
            ..KKKsssssSK....
            ....KssSssSK....
            .....KDDDK......
            .....KKKKK......
        """,
        "back": """
            .....oooooo.....
            ...oohhaaaaoo...
            ..oahhhaaaaaAo..
            .oahhaaaaaaaaAo.
            .oaaaaaaaaaaaAo.
            oaaahhaAahhaaAAo
            oaaaaaaAaaaaaAAo
            oaaaaaaAAaaaaAAo
            oaaaAaaAAaaAaAAo
            oaaAaaaAAaaaAAAo
            oaaAaaAaaAaaAAAo
            oaaAaaAaaAaAaAAo
            oaAaaaAaaAaAaAAo
            oaAaaAaaaAaAaAAo
            .oAaaAaaAaaAAAo.
            .oAAaAaaAaAAAAo.
            ..KvAAaAAaAAVK..
            ...KvvAAAAvVK...
            ...KsssssssSK...
            ...KssSssSsSK...
            ....KDDKKDDK....
            ....KKKKKKKK....
        """,
    }),
}


VIEWS = ("front", "left", "right", "back")  # the sheet's rows, from the top
STEPS = (-1, 0, 1)  # its columns: one foot, standing, the other foot
HEAD = 12  # rows of head at the top of each drawing
SIDE_STRIDE = ("...K{0}{0}KKKK{1}{1}K...", "...KKKK..KKKK...")  # the bottom two rows, seen from the side


def figure(name: str, view: str = "front", step: int = 0) -> list[list[str]]:
    own, drawings = VILLAGERS[name]
    drawing = drawings.get(view, drawings["left"]).split()  # without a "right", both sides look the same
    if len(drawing) != HEIGHT or any(len(line) != WIDTH for line in drawing):
        raise ValueError(f"{name}, {view}, must be {WIDTH} x {HEIGHT} pixels")
    if step:
        drawing = stride(drawing, view, step)
    if view == "right":  # drawn facing left
        drawing = [line[::-1] for line in drawing]
    return [[(SHARED | own)[letter] for letter in line] for line in drawing]


def stride(drawing: list[str], view: str, step: int) -> list[str]:
    """A step: the head sinks one pixel and the feet move."""
    *body, boots, soles = drawing[HEAD:]
    if view in ("left", "right"):
        near = "T" if "T" in boots else "D"
        feet = (near, "o") if step < 0 else ("o", near)  # the far boot is darker
        moved, under = (line.format(*feet) for line in SIDE_STRIDE)
        carried = [column for column, letter in enumerate(boots) if letter == "G"]
        boots = "".join("G" if column in carried else letter for column, letter in enumerate(moved))
        soles = "".join("K" if column in carried else letter for column, letter in enumerate(under))
    else:
        lifted = 4 if step > 0 else 8  # the column where the lifted foot starts
        boots = boots[:lifted] + "KKKK" + boots[lifted + 4:]
        soles = soles[:lifted] + "...." + soles[lifted + 4:]
    below = [*body, boots, soles]
    neck = "".join(under if over == "." else over for over, under in zip(drawing[HEAD - 1], below[0]))
    return ["." * WIDTH, *drawing[:HEAD - 1], neck, *below[1:]]


def sheet(name: str) -> list[list[str]]:
    rows = []
    for view in VIEWS:
        poses = [figure(name, view, step) for step in STEPS]
        side = [CLEAR] * ((FRAME - WIDTH) // 2)
        empty = [CLEAR] * FRAME * len(STEPS)
        rows += [empty] * TOP
        rows += [[pixel for pose in poses for pixel in side + pose[y] + side] for y in range(HEIGHT)]
        rows += [empty] * (FRAME - TOP - HEIGHT)
    return rows


if __name__ == "__main__":
    folder = Path(__file__).parent.parent / "static" / "characters"
    folder.mkdir(exist_ok=True)
    for name in VILLAGERS:
        (folder / f"{name}.png").write_bytes(png(sheet(name), 1))
        print(f"Drew {name}.png")
