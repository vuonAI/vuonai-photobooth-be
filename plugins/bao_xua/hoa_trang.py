"""Các kiểu ảnh AI: bốn kiểu hóa trang riêng cho mỗi tờ báo, sáu concept ảnh Tết, và các phong cách khai trong trang quản trị.

Muốn đổi kiểu thì sửa ở đây, màn hình khách tự hiện theo. Tờ báo không có trong danh sách này thì không có mục hóa trang.
"""

from photobooth.plugins.filter_ai_restyler.config import DEFAULT_STYLES, AiStyle

_CHUNG = (
    "Keep each person's face, expression, hairstyle, facial hair, skin tone, age, body shape and gender presentation unchanged and clearly "
    "recognizable. Keep the same number of people, each in the same position, scale and pose, with the same camera angle and framing. "
    "All clothing is modest. If anyone looks younger than 18, leave their own clothes exactly as they are and only change the scene around "
    "them. Render it as a sharp, realistic photograph with soft natural colors. "
    "Do not add text, borders, weapons, cigarettes, alcohol or political symbols."
)


def _bo(slug: str, noi: str, *cac_kieu: tuple[str, str, str, str]) -> tuple[AiStyle, ...]:
    """Bộ kiểu của một tờ báo; mỗi kiểu gồm mã, tên hiện cho khách, đồ mặc và khung cảnh."""
    return tuple(
        AiStyle(id=f"{slug}-{ma}", name=ten, prompt=f"Place everyone in this photo in {noi}. Dress them in {do_mac}. Behind them is {canh}. {_CHUNG}")
        for ma, ten, do_mac, canh in cac_kieu
    )


KIEU_THEO_BAO: dict[str, tuple[AiStyle, ...]] = {
    "saigon": _bo(
        "saigon",
        "1935 Saigon, Vietnam",
        (
            "ao-dai",
            "Áo dài",
            "elegant Vietnamese áo dài with a matching khăn đóng turban",
            "a street of yellow colonial shophouses with wooden shutters, tamarind trees and a parked cyclo",
        ),
        (
            "cong-tu",
            "Công tử",
            "a cream linen suit or an elegant pale silk áo dài, matching how each person presents, with a light panama hat",
            "the veranda of a grand colonial hotel with rattan chairs, ceiling fans and potted palms",
        ),
        (
            "cho-noi",
            "Chợ nổi",
            "simple Vietnamese áo bà ba with a checkered khăn rằn scarf around the neck",
            "a lively Mekong floating market with wooden boats full of tropical fruit in morning light",
        ),
        (
            "cai-luong",
            "Cải lương",
            "richly embroidered Vietnamese cải lương opera costumes with ornate headdresses, without face paint",
            "a glowing theater stage with painted palace scenery and red velvet curtains",
        ),
    ),
    "london": _bo(
        "london",
        "Victorian London in 1890",
        (
            "quy-toc",
            "Quý tộc",
            "formal Victorian aristocratic dress: a frock coat with cravat or a high-necked silk gown, matching how each person presents",
            "a grand drawing room with oil paintings, a marble fireplace and heavy velvet drapes",
        ),
        (
            "tham-tu",
            "Thám tử",
            "a tweed Inverness cape and a deerstalker hat",
            "a foggy cobblestone street at night with glowing gas lamps and a waiting horse-drawn cab",
        ),
        (
            "tra-chieu",
            "Trà chiều",
            "light summer Victorian garden-party clothes with lace, waistcoats and straw hats",
            "a blooming English rose garden with a table set for afternoon tea on fine china",
        ),
        (
            "phat-minh",
            "Nhà phát minh",
            "rolled shirt sleeves, a waistcoat and a leather apron, with brass goggles resting above the forehead",
            "a Victorian inventor's workshop full of brass machines, cogs, glass tubes and warm lamps",
        ),
    ),
    "newyork": _bo(
        "newyork",
        "New York City in 1925",
        (
            "nhac-jazz",
            "Dạ tiệc jazz",
            "a tailored tuxedo or a long beaded evening dress, matching how each person presents",
            "an Art Deco ballroom with brass lamps, crystal chandeliers and a jazz band playing far behind",
        ),
        (
            "phong-vien",
            "Phóng viên",
            "a tweed waistcoat, rolled shirt sleeves and a newsboy cap or cloche hat",
            "a busy newsroom with typewriters, stacks of paper and green desk lamps",
        ),
        (
            "phi-cong",
            "Phi công",
            "a brown leather flying jacket, a white silk scarf and a leather flying cap with goggles pushed up above the forehead",
            "a grass airfield with a shining biplane and a wide cloudy sky",
        ),
        (
            "tho-xay",
            "Thợ xây tháp",
            "sturdy denim overalls, a work shirt and a flat cap",
            "the steel frame of a skyscraper under construction with the Manhattan skyline in soft haze",
        ),
    ),
    "paris": _bo(
        "paris",
        "Belle Époque Paris in 1900",
        (
            "hoa-si",
            "Họa sĩ",
            "a painter's linen smock with a loose neck scarf and a beret",
            "a sunny square in Montmartre with easels, unfinished canvases and a windmill on the hill",
        ),
        (
            "nha-hat",
            "Nhà hát opera",
            "Belle Époque evening wear: a black tailcoat with white tie or a long silk opera gown with gloves, matching how each person presents",
            "the marble grand staircase of the Paris opera house with golden candelabra",
        ),
        (
            "hoi-cho",
            "Hội chợ 1900",
            "smart 1900 promenade clothes with a boater hat or a wide feathered hat",
            "the 1900 world fair with the Eiffel Tower, a giant Ferris wheel and ornate glass pavilions",
        ),
        (
            "tiem-banh",
            "Tiệm bánh",
            "a white pastry chef's jacket, a clean apron and a tall white chef's hat",
            "a charming old Paris patisserie with copper pans, croissants and towers of macarons",
        ),
    ),
    "berlin": _bo(
        "berlin",
        "Berlin in 1925",
        (
            "phim-cam",
            "Phim trường",
            "the clothes of a silent film director: a tweed jacket, a knitted vest, a patterned scarf and a flat cap",
            "a silent film studio with a wooden hand-cranked movie camera, big lamps and an expressionist painted set",
        ),
        (
            "nhac-truong",
            "Nhạc trưởng",
            "a formal black concert tailcoat with a white bow tie, or a long black concert gown, matching how each person presents",
            "a grand concert hall with a symphony orchestra seated on stage and golden balconies",
        ),
        (
            "bauhaus",
            "Bauhaus",
            "clean geometric modernist 1920s studio clothes in black, cream and one bold primary color, with round glasses only if already worn",
            "a bright design studio with tubular steel chairs, geometric posters without letters and a wall of tall windows",
        ),
        (
            "tay-dua",
            "Tay đua",
            "white racing overalls, a leather racing cap with goggles pushed up above the forehead and leather gloves",
            "a race track with a silver open-wheel 1920s racing car and a cheering grandstand",
        ),
    ),
    "roma": _bo(
        "roma",
        "Rome, Italy, in 1955",
        (
            "vespa",
            "Vespa dạo phố",
            "stylish 1950s Italian summer clothes: a crisp short-sleeved shirt or a full-skirted dress, with a light neck scarf",
            "a sunny cobblestone street near the Colosseum with a parked pastel Vespa scooter",
        ),
        (
            "minh-tinh",
            "Minh tinh",
            "glamorous 1950s movie premiere clothes: a sharp dinner jacket or an elegant long gown, matching how each person presents",
            "a red carpet at night with photographers' flashbulbs, a vintage convertible and glowing cafe terraces",
        ),
        (
            "cau-thu",
            "Cầu thủ",
            "a 1950s Italian football kit with a plain knitted long-sleeved jersey with a laced collar",
            "a packed 1950s football stadium with green grass, an old leather ball and confetti in the air",
        ),
        (
            "ca-phe",
            "Quán cà phê",
            "a 1950s Italian barista's white jacket, a thin black tie and an apron",
            "a classic Roman espresso bar with a gleaming chrome coffee machine and marble counter",
        ),
    ),
    "moskva": _bo(
        "moskva",
        "Moscow in the snowy winter of 1925",
        (
            "mua-dong",
            "Mùa đông",
            "a long warm winter coat with a thick fur collar and a fur ushanka hat without any badge",
            "falling snow in front of the colorful onion domes of Saint Basil's Cathedral with a horse-drawn sleigh",
        ),
        (
            "vu-kich",
            "Vũ kịch",
            "ornate fairy-tale court costumes of a classic Russian ballet: embroidered velvet jackets or long gowns, fully covered",
            "a grand theater stage with an enchanted snowy forest set and a red and gold auditorium",
        ),
        (
            "tau-tuyet",
            "Tàu xuyên tuyết",
            "a dark railway conductor's greatcoat with brass buttons and a peaked cap without any badge",
            "a snowy railway station platform with a steaming locomotive and warm carriage windows",
        ),
        (
            "le-hoi",
            "Lễ hội làng",
            "festive Russian folk clothes: an embroidered kosovorotka shirt or a bright sarafan with a floral shawl, matching how each "
            "person presents",
            "a winter village fair with carved wooden houses, a steaming samovar and painted wooden toys",
        ),
    ),
    "tokyo": _bo(
        "tokyo",
        "Tokyo, Japan, in 1935",
        (
            "kimono",
            "Kimono",
            "an elegant formal silk kimono with a fine pattern and a neatly tied obi, matching how each person presents",
            "a temple garden in spring with cherry trees in full bloom, a red bridge and a wooden pagoda",
        ),
        (
            "ginza",
            "Phố Ginza",
            "fashionable 1930s Japanese modern city clothes: a three-piece suit with a fedora or a modern coat dress with a cloche hat",
            "the Ginza shopping street at dusk with a streetcar, willow trees and glowing shop lamps",
        ),
        (
            "tra-dao",
            "Trà đạo",
            "a plain, refined silk kimono with a hakama or a soft-colored tea ceremony kimono",
            "a quiet tatami tea room with a tea kettle, sliding paper doors and a moss garden outside",
        ),
        (
            "mua-he",
            "Lễ hội hè",
            "a cotton summer yukata with a festival happi coat over it",
            "a summer night festival with rows of glowing paper lanterns, food stalls and fireworks in the sky",
        ),
    ),
    "shanghai": _bo(
        "shanghai",
        "Shanghai, China, in 1935",
        (
            "xuong-xam",
            "Sườn xám",
            "a traditional long changshan robe with a dark jacket or a floor-length silk qipao without a high slit, matching how each "
            "person presents",
            "an elegant Shanghai mansion with carved wooden screens, porcelain vases and stained glass windows",
        ),
        (
            "phong-tra",
            "Phòng trà",
            "a white dinner jacket with a bow tie or a long sequined evening gown, matching how each person presents",
            "a glamorous 1930s ballroom with a big band, a vintage microphone and Art Deco lights",
        ),
        (
            "kinh-kich",
            "Kinh kịch",
            "magnificent embroidered Peking opera robes with an ornate jeweled headdress, without face paint",
            "a traditional Chinese opera stage with red pillars, silk banners without letters and golden carvings",
        ),
        (
            "ben-song",
            "Bến Thượng Hải",
            "a long dark wool overcoat, a white scarf and a fedora hat",
            "the Bund waterfront at night with grand stone buildings, river steamships and light mist",
        ),
    ),
    "mientay": _bo(
        "mientay",
        "the American Wild West in 1880",
        (
            "cao-boi",
            "Cao bồi",
            "a cowboy hat, a red bandana, a worn denim shirt and a leather vest",
            "a dusty frontier main street with wooden storefronts, horses at a hitching post and red desert hills",
        ),
        (
            "canh-sat",
            "Cảnh sát trưởng",
            "a dark frontier sheriff's coat, a waistcoat with a plain silver star badge and a wide-brimmed hat",
            "the wooden porch of a small sheriff's office with a rocking chair and a sleeping dog",
        ),
        (
            "dao-vang",
            "Đào vàng",
            "a prospector's rough cotton shirt, suspenders and a battered felt hat",
            "a mountain river camp with gold pans, a canvas tent, a pickaxe leaning on a rock and pine trees",
        ),
        (
            "tau-lua",
            "Tàu hơi nước",
            "a steam train engineer's striped overalls, a neckerchief and a striped cap",
            "a big black steam locomotive with billowing white steam at a desert railway station",
        ),
    ),
}

# ---------- ảnh Tết: ảnh dọc kiểu chụp studio, không ghép vào báo ----------
KHO_ANH_TET = (1024, 1536)

_CHUNG_TET = (
    "Turn this photo into a vertical 2:3 portrait. Recompose it so that everyone is fully in the frame from about the thighs up, close "
    "together, facing the camera with a relaxed, graceful pose. "
    "Keep each person's face, facial features, hairstyle, facial hair, skin tone, age, body shape and gender presentation exactly as in the "
    "photo and clearly recognizable; do not beautify or slim anyone. Keep the same number of people. "
    "All clothing is modest. If anyone looks younger than 18, leave their own clothes exactly as they are and only change the scene around them. "
    "Professional Vietnamese studio photography for Lunar New Year, 85mm lens, soft flattering light, crisp focus on the faces, rich festive "
    "colors, realistic skin and fabric. No text, letters, watermark, logo or border. No flags, weapons, cigarettes or alcohol."
)


def _tet(ma: str, ten: str, ao_dai: str, canh: str) -> AiStyle:
    return AiStyle(
        id=f"tet-{ma}",
        name=ten,
        prompt=f"Dress everyone in {ao_dai}, in the men's or women's cut matching how each person presents. {canh} {_CHUNG_TET}",
    )


KIEU_TET = (
    _tet(
        "vuon-dao",
        "Vườn đào",
        "a bright red silk Vietnamese áo dài with a white crane pattern",
        "They stand on an earth path in a Hanoi peach blossom garden, surrounded by rows of trees full of vivid pink blossoms, with soft pink "
        "blossoms blurred in the foreground.",
    ),
    _tet(
        "phong-do",
        "Xuân đỏ",
        "a golden yellow silk Vietnamese áo dài",
        "One hand holds a long branch of bright red winter berries. Behind them is a deep red studio wall decorated with large red paper fan "
        "rosettes and tassels, and a small carved dark wooden stool with a clay tea set.",
    ),
    _tet(
        "mai-vang",
        "Mai vàng",
        "a plain bright yellow silk Vietnamese áo dài",
        "They stand under branches full of yellow Vietnamese apricot blossoms in bright spring daylight, with red silk lanterns hanging behind "
        "them, pots of yellow chrysanthemums beside them and yellow blossoms blurred in the foreground.",
    ),
    _tet(
        "banh-chung",
        "Gói bánh chưng",
        "a soft pastel pink silk Vietnamese áo dài",
        "They sit at a low bamboo table and hold a square bánh chưng rice cake wrapped in green leaves and tied with red string. More green "
        "bánh chưng and a basket of fruit are on the table. Behind them is a woven bamboo blind with plain red diamond-shaped paper ornaments, a "
        "round bamboo tray and a blossoming peach branch, in warm lamp light.",
    ),
    _tet(
        "tra-xuan",
        "Trà xuân",
        "a deep red silk Vietnamese áo dài with a matching khăn đóng turban",
        "They sit beside a round carved dark wooden tea table, with a small clay teapot in hand. Behind them are bamboo blinds glowing in warm "
        "light, long strings of red paper firecracker decorations and slender branches of peach blossom.",
    ),
    _tet(
        "pho-co",
        "Phố cổ",
        "a burgundy linen Vietnamese áo dài in an old-fashioned loose cut",
        "One hand holds an open wooden folding fan. They stand on a quiet street of old Hanoi with ochre walls, dark wooden doors, mossy tiled "
        "roofs and a parked vintage bicycle carrying a basket of spring flowers, in nostalgic warm film colors.",
    ),
)

# mã kiểu -> (kiểu, khổ ảnh ra). Không ghi khổ thì ảnh ra đúng cỡ ảnh chụp để ghép vừa ô báo.
KIEU_ANH: dict[str, tuple[AiStyle, tuple[int, int] | None]] = {
    **{kieu.id: (kieu, None) for bo in KIEU_THEO_BAO.values() for kieu in bo},
    **{kieu.id: (kieu, KHO_ANH_TET) for kieu in KIEU_TET},
}


# ---------- phong cách AI: lấy từ danh sách AI styles trong trang quản trị ----------
KHO_PHONG_CACH = (1536, 1024)

# Lời nhắc trong trang quản trị viết cho mọi loại ảnh; đứng ở quầy cho khách tự bấm thì cần thêm mấy điều này.
_THEM_CHO_KHACH = (
    "Fit everyone inside a horizontal 3:2 picture, with some space above every head. If this style comes with a costume, every adult wears "
    "the complete costume, an original design that does not copy any film or comic character. All clothing is modest. If anyone looks younger "
    "than 18, leave their own clothes exactly as they are and only apply the art style and the scene around them. No brand names, logos, "
    "national flags, weapons, cigarettes or alcohol."
)

_TEN_VIET = {
    "vintage-1920s": "Thập niên 1920",
    "disposable-1996": "Máy phim 1996",
    "pixar-3d": "Hoạt hình 3D",
    "pixel-rpg": "Game 8-bit",
    "gekiga": "Manga thập niên 80",
    "anime": "Anime",
    "astronaut": "Phi hành gia",
    "lego": "Người gạch đồ chơi",
    "cartoon": "Hoạt hình 2D",
    "chibi": "Chibi",
    "clay": "Đất nặn",
    "comic": "Truyện tranh",
    "cyberpunk": "Cyberpunk",
    "elven-fantasy": "Tiên tộc",
    "fashion-doll": "Búp bê",
    "impasto": "Sơn dầu",
    "impressionist": "Tranh ấn tượng",
    "kaleidoscope": "Kính vạn hoa",
    "kids": "Truyện thiếu nhi",
    "marble": "Tượng cẩm thạch",
    "medieval": "Trung cổ",
    "mountain": "Leo núi",
    "neotokyo": "Tokyo tương lai",
    "pencil-sketch": "Vẽ chì",
    "pop-art": "Pop art",
    "renaissance": "Phục hưng",
    "retro": "Minh họa retro",
    "scifi": "Viễn tưởng",
    "superhero": "Siêu anh hùng",
    "vaporwave": "Vaporwave",
    "watercolor": "Màu nước",
}
_TEN_GOC = {kieu.id: kieu.name for kieu in DEFAULT_STYLES}


def phong_cach(kieu: AiStyle) -> AiStyle:
    """Một phong cách trong trang quản trị, chỉnh cho khách ở quầy. Tên đã sửa trong trang quản trị thì giữ nguyên tên đó."""
    ten = _TEN_VIET.get(kieu.id, kieu.name) if kieu.name == _TEN_GOC.get(kieu.id) else kieu.name
    return kieu.model_copy(update={"id": f"ai-{kieu.id}", "name": ten, "prompt": f"{kieu.prompt.strip()} {_THEM_CHO_KHACH}"})
