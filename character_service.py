from __future__ import annotations

from contextlib import closing
import json
import re
import sqlite3
from typing import Any

import character_art
import database


_CATEGORIES = {
    "skin": "Màu da",
    "face": "Khuôn mặt",
    "eyes": "Đôi mắt",
    "mouth": "Miệng",
    "expression": "Biểu cảm",
    "hair": "Kiểu tóc",
    "hair_color": "Màu tóc",
    "style": "Phong cách",
    "top": "Áo",
    "bottom": "Quần / váy",
    "shoes": "Giày",
    "hat": "Mũ",
    "glasses": "Kính",
    "bag": "Túi",
    "necklace": "Vòng cổ",
    "wings": "Cánh",
    "hair_accessory": "Phụ kiện tóc",
    "accessory": "Phụ kiện",
    "armor": "Giáp",
    "gloves": "Găng tay",
    "belt": "Thắt lưng",
    "weapon": "Vũ khí",
    "effect": "Hiệu ứng phép",
}
_DEFAULT_APPEARANCE = {
    "skin": "skin_peach",
    "face": "face_round",
    "eyes": "eyes_shine",
    "mouth": "mouth_smile",
    "expression": "expression_joy",
    "hair": "hair_short",
    "hair_color": "hair_brown",
    "style": "style_explorer",
    "top": "top_tunic",
    "bottom": "bottom_trousers",
    "shoes": "shoes_boots",
    "hat": "hat_none",
    "glasses": "glasses_none",
    "bag": "bag_none",
    "necklace": "necklace_none",
    "wings": "wings_none",
    "hair_accessory": "hair_accessory_none",
    "accessory": "accessory_none",
    "armor": "armor_none",
    "gloves": "gloves_none",
    "belt": "belt_none",
    "weapon": "weapon_none",
    "effect": "effect_none",
}


def _item(
    item_id: str,
    category: str,
    name: str,
    description: str,
    *,
    cost: int = 0,
    unlock: str = "gp",
    value: str = "",
    rarity: str = "common",
) -> tuple[str, str, str, str, str, int, str, str, str]:
    return (item_id, category, name, description, item_id, cost, unlock, value, rarity)


_DEFAULT_ITEMS = (
    _item("style_explorer", "style", "Nhà thám hiểm", "Áo choàng viền vàng.", unlock="starter"),
    _item("style_mage", "style", "Pháp sư tinh tú", "Áo choàng tím thêu sao.", cost=90, rarity="rare"),
    _item("style_knight", "style", "Hiệp sĩ ánh trăng", "Giáp bạc mở ở cấp 4.", unlock="level", value="4", rarity="rare"),
    _item("style_scholar", "style", "Học giả cổ thư", "Dải choàng tím của học giả.", unlock="starter"),
    _item("style_warrior", "style", "Chiến bào hộ vệ", "Choàng vai đỏ và phù hiệu thép.", unlock="starter"),
    _item("style_mage_path", "style", "Áo choàng tinh tú", "Áo choàng dài thêu sao của pháp sư.", unlock="starter"),
    _item("style_archer", "style", "Áo choàng kiểm lâm", "Áo choàng lá và ống tên sau vai.", unlock="starter"),
    _item("style_healer", "style", "Khăn choàng ánh sáng", "Khăn choàng ngà viền vàng của trị liệu sư.", unlock="starter"),
    _item("skin_peach", "skin", "Đào ấm", "Tông da đào.", unlock="starter"),
    _item("skin_amber", "skin", "Hổ phách", "Tông da hổ phách.", unlock="starter"),
    _item("skin_rose", "skin", "Hồng sương", "Tông da hồng nhẹ.", cost=55),
    _item("skin_mocha", "skin", "Cacao", "Tông da cacao ấm.", cost=55),
    _item("skin_olive", "skin", "Ô liu", "Tông da ô liu tự nhiên.", cost=55),
    _item("skin_umber", "skin", "Hạt dẻ đậm", "Tông da hạt dẻ đậm.", cost=55),
    _item("face_round", "face", "Mặt tròn", "Đường nét tròn thân thiện.", unlock="starter"),
    _item("face_heart", "face", "Mặt trái tim", "Gò má đầy, cằm thanh.", cost=40),
    _item("face_oval", "face", "Mặt trái xoan", "Khuôn mặt thon mềm.", unlock="starter"),
    _item("face_diamond", "face", "Mặt kim cương", "Gò má nổi bật, cằm gọn.", cost=50),
    _item("face_soft_square", "face", "Mặt vuông mềm", "Đường hàm cân đối.", cost=50),
    _item("eyes_shine", "eyes", "Mắt long lanh", "Mắt tròn bắt sáng.", unlock="starter"),
    _item("eyes_soft", "eyes", "Mắt dịu dàng", "Mí cong mềm mại.", cost=35),
    _item("eyes_star", "eyes", "Mắt tinh tú", "Ánh sao nhiều lớp trong tròng mắt.", cost=100, rarity="rare"),
    _item("eyes_cat", "eyes", "Mắt mèo", "Đuôi mắt sắc cá tính.", cost=70),
    _item("eyes_wink", "eyes", "Mắt nháy", "Một mắt mở, một mắt nháy.", cost=70),
    _item("eyes_sapphire", "eyes", "Mắt lam", "Tròng mắt xanh sapphire.", cost=80, rarity="rare"),
    _item("mouth_smile", "mouth", "Nụ cười", "Nụ cười cong nhẹ.", unlock="starter"),
    _item("mouth_neutral", "mouth", "Bình thản", "Nét miệng tự nhiên.", cost=25, unlock="starter"),
    _item("mouth_cat", "mouth", "Cười mèo", "Nụ cười tinh nghịch.", unlock="achievement", value="perfect", rarity="rare"),
    _item("mouth_open", "mouth", "Ngạc nhiên", "Miệng mở nhỏ đáng yêu.", cost=35),
    _item("mouth_pout", "mouth", "Chu môi", "Môi chúm tinh nghịch.", cost=35),
    _item("mouth_laugh", "mouth", "Cười rạng rỡ", "Nụ cười lớn có răng.", cost=55),
    _item("expression_joy", "expression", "Vui vẻ", "Má hồng và ánh mắt lấp lánh.", unlock="starter"),
    _item("expression_calm", "expression", "Điềm tĩnh", "Biểu cảm nhẹ nhàng.", unlock="starter"),
    _item("expression_confident", "expression", "Tự tin", "Lông mày quyết đoán.", cost=55),
    _item("expression_shy", "expression", "E thẹn", "Má ửng hồng.", cost=55),
    _item("expression_surprised", "expression", "Bất ngờ", "Ánh mắt mở to.", cost=55),
    _item("hair_short", "hair", "Tóc ngắn", "Tóc gọn, mái tỉa lớp.", unlock="starter"),
    _item("hair_long", "hair", "Tóc dài", "Tóc dài qua vai, nhiều lọn.", cost=60),
    _item("hair_curly", "hair", "Tóc xoăn", "Lọn xoăn bồng nhiều tầng.", cost=70),
    _item("hair_bob", "hair", "Tóc bob", "Tóc bob ôm cằm.", unlock="starter"),
    _item("hair_ponytail", "hair", "Tóc đuôi ngựa", "Đuôi tóc cao buộc gọn.", cost=65),
    _item("hair_twintails", "hair", "Tóc hai bên", "Hai bím tóc buộc nơ.", cost=75),
    _item("hair_braid", "hair", "Tóc tết", "Bím tóc dài tết bên.", cost=75),
    _item("hair_bun", "hair", "Tóc búi", "Tóc búi tròn thanh lịch.", cost=70),
    _item("hair_wavy", "hair", "Tóc gợn sóng", "Lọn tóc uốn sóng mềm.", cost=70),
    _item("hair_side_swept", "hair", "Tóc mái lệch", "Mái dài lệch một bên.", cost=65),
    _item("hair_brown", "hair_color", "Nâu hạt dẻ", "Màu nâu ấm.", unlock="starter"),
    _item("hair_blue", "hair_color", "Xanh biển", "Màu xanh biển.", cost=55),
    _item("hair_pink", "hair_color", "Hồng đào", "Màu hồng đào.", cost=55),
    _item("hair_black", "hair_color", "Đen ánh tím", "Màu đen ánh tím.", cost=50),
    _item("hair_blonde", "hair_color", "Vàng mật ong", "Màu vàng mật ong.", unlock="starter"),
    _item("hair_silver", "hair_color", "Bạc ánh trăng", "Màu bạc lạnh.", cost=80, rarity="rare"),
    _item("hair_mint", "hair_color", "Xanh bạc hà", "Màu xanh bạc hà.", cost=65),
    _item("hair_auburn", "hair_color", "Đỏ đồng", "Màu đỏ nâu ánh đồng.", cost=65),
    _item("top_tunic", "top", "Áo tunic thám hiểm", "Tunic nhiều lớp, huy hiệu sao.", unlock="starter"),
    _item("top_robe", "top", "Áo choàng pháp sư", "Áo choàng tím thêu tinh tú.", cost=85, rarity="rare"),
    _item("top_hoodie", "top", "Áo hoodie", "Hoodie có mũ, dây rút và túi.", cost=65),
    _item("top_armor", "top", "Giáp vàng", "Giáp fantasy mở ở cấp 3.", unlock="level", value="3", rarity="rare"),
    _item("top_school_blazer", "top", "Đồng phục blazer", "Blazer học đường, cà vạt và huy hiệu.", unlock="starter"),
    _item("top_sailor_uniform", "top", "Đồng phục thủy thủ", "Cổ áo sailor và nơ đỏ.", cost=85),
    _item("top_sports_jersey", "top", "Áo thể thao", "Jersey phối sọc năng động.", cost=65),
    _item("top_cardigan", "top", "Áo cardigan", "Cardigan len có cúc và họa tiết.", cost=70),
    _item("top_royal_dress", "top", "Thân váy hoàng gia", "Thân váy nơ ngọc trai.", cost=110, rarity="rare"),
    _item("top_alchemist_coat", "top", "Áo khoác giả kim", "Áo blouse có ve áo và túi.", cost=90),
    _item("top_warrior_armor", "top", "Giáp chiến binh", "Thân giáp đỏ, tabard và huy hiệu thép.", unlock="starter", rarity="rare"),
    _item("top_mage_robe", "top", "Pháp bào tinh tú", "Áo choàng dài với đường viền phép thuật.", unlock="starter", rarity="rare"),
    _item("top_archer_doublet", "top", "Áo da cung thủ", "Áo da nhiều lớp, đai chéo và nẹp vai.", unlock="starter", rarity="rare"),
    _item("top_healer_tunic", "top", "Áo trị liệu sư", "Áo tunic ngà với thánh hiệu chữ thập.", unlock="starter", rarity="rare"),
    _item("bottom_trousers", "bottom", "Quần thám hiểm", "Quần ống gọn có đường may.", unlock="starter"),
    _item("bottom_skirt", "bottom", "Váy xếp ly", "Váy xếp ly có nẹp viền.", unlock="starter"),
    _item("bottom_shorts", "bottom", "Quần short", "Quần short thể thao.", cost=50),
    _item("bottom_joggers", "bottom", "Quần jogger", "Jogger bo gấu.", cost=55),
    _item("bottom_leggings", "bottom", "Quần legging", "Quần ôm linh hoạt.", cost=50),
    _item("bottom_ranger", "bottom", "Quần ranger", "Quần dã ngoại có túi hộp.", cost=70),
    _item("bottom_long_skirt", "bottom", "Váy dài", "Váy dài xếp nếp, nẹp sáng.", cost=75),
    _item("bottom_overalls", "bottom", "Quần yếm", "Quần yếm denim có túi trước.", cost=80),
    _item("bottom_warrior", "bottom", "Quần giáp chiến binh", "Quần chiến đấu có giáp gối và đai.", unlock="starter", rarity="rare"),
    _item("bottom_mage_robe", "bottom", "Vạt áo pháp sư", "Vạt choàng dài xếp nếp, viền rune.", unlock="starter", rarity="rare"),
    _item("bottom_archer_leggings", "bottom", "Quần da cung thủ", "Quần ôm với túi và giáp đùi.", unlock="starter", rarity="rare"),
    _item("bottom_healer", "bottom", "Vạt áo trị liệu sư", "Vạt áo sáng màu viền vàng.", unlock="starter", rarity="rare"),
    _item("shoes_boots", "shoes", "Ủng thám hiểm", "Ủng cao cổ có nẹp da.", unlock="starter"),
    _item("shoes_sneakers", "shoes", "Giày thể thao", "Sneaker có dây và đế sáng.", cost=45),
    _item("shoes_loafers", "shoes", "Giày loafer", "Loafer da có khóa kim loại.", unlock="starter"),
    _item("shoes_high_tops", "shoes", "Giày high-top", "Giày cổ cao phong cách thể thao.", cost=55),
    _item("shoes_sandals", "shoes", "Sandal", "Sandal quai chéo.", cost=40),
    _item("shoes_mary_janes", "shoes", "Giày Mary Jane", "Giày quai ngang học đường.", cost=55),
    _item("shoes_mage_boots", "shoes", "Ủng pháp sư", "Ủng tím đính sao.", cost=90, rarity="rare"),
    _item("shoes_greaves", "shoes", "Giáp chân", "Giáp bạc viền vàng.", cost=100, unlock="level", value="5", rarity="rare"),
    _item("shoes_warrior", "shoes", "Ủng giáp chiến binh", "Ủng chiến đấu có nẹp và phù hiệu.", unlock="starter", rarity="rare"),
    _item("shoes_mage", "shoes", "Ủng pháp sư tinh tú", "Ủng tím thêu sao và viền bạc.", unlock="starter", rarity="rare"),
    _item("shoes_archer", "shoes", "Ủng da cung thủ", "Ủng nhẹ có quai và khóa đồng.", unlock="starter", rarity="rare"),
    _item("shoes_healer", "shoes", "Ủng trị liệu sư", "Ủng ngà với dấu thánh hiệu.", unlock="starter", rarity="rare"),
    _item("hat_none", "hat", "Không đội mũ", "Không trang bị mũ.", unlock="starter"),
    _item("hat_wizard", "hat", "Mũ pháp sư", "Mũ chóp thêu sao.", cost=100, rarity="rare"),
    _item("hat_crown", "hat", "Vương miện chiến thắng", "Phần thưởng diệt Boss.", unlock="achievement", value="boss_slayer", rarity="epic"),
    _item("hat_beret", "hat", "Mũ beret", "Beret đỏ phong cách họa sĩ.", cost=60),
    _item("hat_academy", "hat", "Mũ học viện", "Mũ tốt nghiệp có tua vàng.", cost=75),
    _item("hat_flower", "hat", "Vòng hoa", "Vòng hoa lá và nụ nhỏ.", cost=70),
    _item("hat_mage_hood", "hat", "Mũ trùm pháp sư", "Mũ vải chóp thấp có phù hiệu tinh tú.", unlock="starter", rarity="rare"),
    _item("glasses_none", "glasses", "Không đeo kính", "Không trang bị kính.", unlock="starter"),
    _item("glasses_round", "glasses", "Kính tròn", "Kính gọng tròn.", cost=40),
    _item("glasses_star", "glasses", "Kính ngôi sao", "Gọng hình sao.", cost=65),
    _item("glasses_moon", "glasses", "Kính ánh trăng", "Kính gọng lam mảnh.", cost=60),
    _item("bag_none", "bag", "Không mang túi", "Không trang bị túi.", unlock="starter"),
    _item("bag_satchel", "bag", "Túi thám hiểm", "Túi da đeo chéo.", cost=45),
    _item("bag_backpack", "bag", "Balo học đường", "Balo có quai, nắp và khóa.", cost=65),
    _item("bag_blossom", "bag", "Túi hoa", "Túi hoa có cánh trang trí.", cost=70),
    _item("necklace_none", "necklace", "Không đeo vòng", "Không trang bị vòng cổ.", unlock="starter"),
    _item("necklace_pearl", "necklace", "Vòng ngọc trai", "Chuỗi ngọc trai nhỏ.", cost=55),
    _item("necklace_moon", "necklace", "Mặt trăng bạc", "Dây chuyền mặt trăng.", cost=75),
    _item("necklace_gem", "necklace", "Mặt dây đá quý", "Mặt dây chuyền đá quý.", cost=80),
    _item("wings_none", "wings", "Không có cánh", "Không trang bị cánh.", unlock="starter"),
    _item("wings_fairy", "wings", "Cánh tiên", "Cánh tiên trong mờ.", cost=120, rarity="rare"),
    _item("wings_phoenix", "wings", "Cánh phượng hoàng", "Cánh lửa nhiều lớp.", cost=160, rarity="epic"),
    _item("wings_moon", "wings", "Cánh ánh trăng", "Cánh tím ánh bạc.", unlock="achievement", value="perfect", rarity="epic"),
    _item("hair_accessory_none", "hair_accessory", "Không phụ kiện tóc", "Không trang bị phụ kiện tóc.", unlock="starter"),
    _item("hair_accessory_bow", "hair_accessory", "Nơ tóc", "Nơ vải hai lớp.", cost=35),
    _item("hair_accessory_flower", "hair_accessory", "Hoa cài tóc", "Hoa cài với nhụy vàng.", cost=45),
    _item("hair_accessory_ribbon", "hair_accessory", "Ruy băng", "Ruy băng quấn mái.", cost=40),
    _item("hair_accessory_tiara", "hair_accessory", "Tiara", "Tiara vàng đính đá.", cost=100, rarity="rare"),
    _item("accessory_none", "accessory", "Không phụ kiện", "Không trang bị phụ kiện.", unlock="starter"),
    _item("accessory_scarf", "accessory", "Khăn choàng đỏ", "Khăn vải thắt nơ mềm.", cost=45),
    _item("accessory_star", "accessory", "Hoa tai tinh tú", "Hoa tai mở khóa với huy hiệu Perfect.", unlock="achievement", value="perfect", rarity="rare"),
    _item("accessory_charm", "accessory", "Bùa may mắn", "Bùa nhỏ đính ngôi sao.", cost=40),
    _item("armor_none", "armor", "Không giáp", "Không trang bị lớp giáp ngoài.", unlock="starter"),
    _item("armor_plate", "armor", "Giáp tấm hộ vệ", "Giáp ngực thép, vai bọc vàng và huy hiệu.", unlock="starter", rarity="rare"),
    _item("armor_arcane", "armor", "Giáp rune pháp sư", "Giáp ngực nhẹ khắc tinh tú.", unlock="starter", rarity="rare"),
    _item("armor_leather", "armor", "Giáp da cung thủ", "Giáp da mềm, đường khâu chữ V.", unlock="starter", rarity="rare"),
    _item("armor_healer", "armor", "Giáp thánh hộ", "Áo giáp ngà nhẹ gắn tinh thạch xanh.", unlock="starter", rarity="rare"),
    _item("gloves_none", "gloves", "Không găng tay", "Không trang bị găng tay.", unlock="starter"),
    _item("gloves_gauntlets", "gloves", "Găng giáp", "Găng thép viền vàng bảo vệ bàn tay.", unlock="starter", rarity="rare"),
    _item("gloves_archer", "gloves", "Bao tay cung thủ", "Bao tay da và đai bảo vệ cổ tay.", unlock="starter", rarity="rare"),
    _item("gloves_caster", "gloves", "Găng pháp sư", "Găng tím có rune phát sáng.", unlock="starter", rarity="rare"),
    _item("gloves_healer", "gloves", "Băng tay trị liệu", "Băng tay ngà với tinh thạch xanh.", unlock="starter", rarity="rare"),
    _item("belt_none", "belt", "Không thắt lưng", "Không trang bị thắt lưng.", unlock="starter"),
    _item("belt_warrior", "belt", "Đai chiến binh", "Đai da gắn khóa và túi phụ.", unlock="starter", rarity="rare"),
    _item("belt_mage", "belt", "Đai pháp sư", "Đai tím đính sao phép thuật.", unlock="starter", rarity="rare"),
    _item("belt_archer", "belt", "Đai cung thủ", "Đai da có khóa và túi tên nhỏ.", unlock="starter", rarity="rare"),
    _item("belt_healer", "belt", "Đai trị liệu sư", "Đai lụa cùng mặt dây xanh.", unlock="starter", rarity="rare"),
    _item("weapon_none", "weapon", "Không vũ khí", "Không trang bị vũ khí.", unlock="starter"),
    _item("weapon_sword_shield", "weapon", "Kiếm và khiên", "Kiếm bạc cùng khiên huy hiệu thép.", unlock="starter", rarity="epic"),
    _item("weapon_mage_staff", "weapon", "Trượng tinh tú", "Trượng gỗ gắn tinh thạch tím.", unlock="starter", rarity="epic"),
    _item("weapon_bow", "weapon", "Cung kiểm lâm", "Cung cong, dây cung và mũi tên.", unlock="starter", rarity="epic"),
    _item("weapon_healer_staff", "weapon", "Quyền trượng ánh sáng", "Trượng trị liệu gắn tinh thạch xanh.", unlock="starter", rarity="epic"),
    _item("effect_none", "effect", "Không hiệu ứng", "Không hiển thị hiệu ứng phép.", unlock="starter"),
    _item("effect_arcane", "effect", "Hào quang tinh tú", "Vòng phép và tia sáng tím quanh trượng.", unlock="starter", rarity="rare"),
    _item("effect_heal", "effect", "Ánh sáng trị liệu", "Vòng sáng xanh cùng thánh hiệu phép.", unlock="starter", rarity="rare"),
)
_ITEM_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{1,59}$")
_DEFAULT_JSON = json.dumps(_DEFAULT_APPEARANCE, ensure_ascii=False, sort_keys=True)


def initialize_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS character_items (
            id TEXT PRIMARY KEY,
            category TEXT NOT NULL,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            asset_key TEXT NOT NULL,
            cost_gp INTEGER NOT NULL DEFAULT 0 CHECK (cost_gp >= 0),
            unlock_type TEXT NOT NULL CHECK (
                unlock_type IN ('starter', 'gp', 'level', 'achievement')
            ),
            unlock_value TEXT NOT NULL DEFAULT '',
            rarity TEXT NOT NULL DEFAULT 'common',
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
            created_by INTEGER REFERENCES users(id) ON DELETE RESTRICT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_character_items_category_name
            ON character_items(category, name COLLATE NOCASE);
        CREATE TABLE IF NOT EXISTS player_characters (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE RESTRICT,
            appearance_json TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS character_inventory (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            item_id TEXT NOT NULL REFERENCES character_items(id) ON DELETE RESTRICT,
            acquired_via TEXT NOT NULL CHECK (
                acquired_via IN ('starter', 'purchase', 'level', 'achievement', 'admin')
            ),
            acquired_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (user_id, item_id)
        );
        CREATE INDEX IF NOT EXISTS idx_character_inventory_user
            ON character_inventory(user_id, acquired_at DESC);
        CREATE TABLE IF NOT EXISTS character_item_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            item_id TEXT NOT NULL REFERENCES character_items(id) ON DELETE RESTRICT,
            action TEXT NOT NULL CHECK (
                action IN ('purchase', 'level_unlock', 'achievement_unlock', 'admin_unlock')
            ),
            cost_gp INTEGER NOT NULL DEFAULT 0 CHECK (cost_gp >= 0),
            details TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_character_history_user
            ON character_item_history(user_id, created_at DESC, id DESC);
        """
    )
    connection.executemany(
        """
        INSERT OR IGNORE INTO character_items (
            id, category, name, description, asset_key, cost_gp,
            unlock_type, unlock_value, rarity
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [item[:9] for item in _DEFAULT_ITEMS],
    )


def _require_account(
    connection: sqlite3.Connection, user_id: int, roles: tuple[str, ...]
) -> sqlite3.Row:
    return database._require_account(connection, user_id, roles)


def _ensure_player(connection: sqlite3.Connection, user_id: int) -> None:
    _require_account(connection, user_id, ("student",))
    connection.execute(
        "INSERT OR IGNORE INTO player_characters (user_id, appearance_json) "
        "VALUES (?, ?)",
        (user_id, _DEFAULT_JSON),
    )
    connection.execute(
        """
        INSERT OR IGNORE INTO character_inventory (user_id, item_id, acquired_via)
        SELECT ?, id, 'starter' FROM character_items
        WHERE unlock_type = 'starter'
        """,
        (user_id,),
    )


def _unlock_item(
    connection: sqlite3.Connection,
    user_id: int,
    item_id: str,
    acquired_via: str,
    action: str,
    details: str,
) -> None:
    cursor = connection.execute(
        """
        INSERT OR IGNORE INTO character_inventory (user_id, item_id, acquired_via)
        VALUES (?, ?, ?)
        """,
        (user_id, item_id, acquired_via),
    )
    if cursor.rowcount:
        connection.execute(
            """
            INSERT INTO character_item_history (user_id, item_id, action, details)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, item_id, action, details),
        )


def _synchronize_unlocks(connection: sqlite3.Connection, user_id: int) -> None:
    profile = connection.execute(
        "SELECT total_xp FROM player_profiles WHERE user_id = ?", (user_id,)
    ).fetchone()
    level = int(profile["total_xp"]) // 100 + 1 if profile else 1
    achievements = {
        row["badge_key"]
        for row in connection.execute(
            "SELECT DISTINCT badge_key FROM quiz_badges WHERE user_id = ?",
            (user_id,),
        )
    }
    for item in connection.execute(
        """
        SELECT id, unlock_type, unlock_value FROM character_items
        WHERE is_active = 1 AND unlock_type IN ('level', 'achievement')
        """,
    ):
        if item["unlock_type"] == "level" and level >= int(item["unlock_value"]):
            _unlock_item(
                connection,
                user_id,
                item["id"],
                "level",
                "level_unlock",
                f"Đạt cấp {item['unlock_value']}",
            )
        elif (
            item["unlock_type"] == "achievement"
            and item["unlock_value"] in achievements
        ):
            _unlock_item(
                connection,
                user_id,
                item["id"],
                "achievement",
                "achievement_unlock",
                f"Đạt huy hiệu {item['unlock_value']}",
            )


def _snapshot(connection: sqlite3.Connection, user_id: int) -> dict[str, Any]:
    _ensure_player(connection, user_id)
    _synchronize_unlocks(connection, user_id)
    character = connection.execute(
        "SELECT appearance_json, updated_at FROM player_characters WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    stored_appearance = json.loads(character["appearance_json"])
    appearance = {
        category: stored_appearance.get(category, default_item)
        for category, default_item in _DEFAULT_APPEARANCE.items()
    }
    if appearance != stored_appearance:
        connection.execute(
            """
            UPDATE player_characters
            SET appearance_json = ?, updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ?
            """,
            (json.dumps(appearance, sort_keys=True), user_id),
        )
    profile = connection.execute(
        "SELECT total_xp, total_gp FROM player_profiles WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    owned_ids = {
        row["item_id"]
        for row in connection.execute(
            "SELECT item_id FROM character_inventory WHERE user_id = ?",
            (user_id,),
        )
    }
    items = [
        {
            "id": row["id"],
            "category": row["category"],
            "name": row["name"],
            "description": row["description"],
            "asset_key": row["asset_key"],
            "cost_gp": int(row["cost_gp"]),
            "unlock_type": row["unlock_type"],
            "unlock_value": row["unlock_value"],
            "rarity": row["rarity"],
            "owned": row["id"] in owned_ids,
            "is_active": bool(row["is_active"]),
        }
        for row in connection.execute(
            """
            SELECT i.* FROM character_items i
            LEFT JOIN character_inventory inv
              ON inv.item_id = i.id AND inv.user_id = ?
            WHERE i.is_active = 1 OR inv.user_id IS NOT NULL
            ORDER BY i.category, i.name COLLATE NOCASE
            """,
            (user_id,),
        )
    ]
    badges = [
        row["badge_key"]
        for row in connection.execute(
            """
            SELECT DISTINCT badge_key FROM quiz_badges
            WHERE user_id = ? ORDER BY badge_key
            """,
            (user_id,),
        )
    ]
    return {
        "user_id": user_id,
        "appearance": appearance,
        "updated_at": character["updated_at"],
        "level": (int(profile["total_xp"]) // 100 + 1) if profile else 1,
        "total_xp": int(profile["total_xp"]) if profile else 0,
        "total_gp": int(profile["total_gp"]) if profile else 0,
        "badges": badges,
        "items": items,
    }


def get_player_character(user_id: int) -> dict[str, Any]:
    with database._write_connection() as connection:
        return _snapshot(connection, user_id)


def _can_view_character(
    connection: sqlite3.Connection, viewer: sqlite3.Row, target_id: int
) -> bool:
    if viewer["role"] == "administrator":
        return True
    if viewer["role"] == "student":
        return int(viewer["id"]) == target_id
    if viewer["role"] == "teacher":
        return connection.execute(
            """
            SELECT 1 FROM classes c
            JOIN class_members cm ON cm.class_id = c.id
            WHERE c.teacher_id = ? AND cm.user_id = ? LIMIT 1
            """,
            (viewer["id"], target_id),
        ).fetchone() is not None
    if viewer["role"] == "activity_organizer":
        return connection.execute(
            """
            SELECT 1 FROM events e
            JOIN event_members em ON em.event_id = e.id
            WHERE e.organizer_id = ? AND e.can_view_characters = 1
              AND em.user_id = ? LIMIT 1
            """,
            (viewer["id"], target_id),
        ).fetchone() is not None
    return False


def get_character_for_viewer(
    viewer_id: int, target_student_id: int
) -> dict[str, Any]:
    with database._write_connection() as connection:
        viewer = _require_account(
            connection,
            viewer_id,
            ("administrator", "teacher", "activity_organizer", "student"),
        )
        target = connection.execute(
            """
            SELECT id FROM users
            WHERE id = ? AND role = 'student' AND is_active = 1
              AND approval_status = 'approved'
            """,
            (target_student_id,),
        ).fetchone()
        if target is None:
            raise LookupError("Student account does not exist.")
        if not _can_view_character(connection, viewer, target_student_id):
            raise PermissionError("You do not have permission to view this character.")
        return _snapshot(connection, target_student_id)


def list_quiz_participant_characters(
    viewer_id: int, quiz_id: int, target_student_ids: list[int]
) -> dict[int, dict[str, Any]]:
    if (
        not isinstance(target_student_ids, list)
        or len(target_student_ids) > 100
        or any(
            not isinstance(user_id, int) or isinstance(user_id, bool) or user_id < 1
            for user_id in target_student_ids
        )
    ):
        raise ValueError("A valid list of up to 100 student IDs is required.")
    with database._write_connection() as connection:
        viewer = _require_account(
            connection,
            viewer_id,
            ("administrator", "teacher", "student"),
        )
        if connection.execute(
            "SELECT 1 FROM quizzes WHERE id = ?", (quiz_id,)
        ).fetchone() is None:
            raise LookupError("Quiz Battle does not exist.")
        permitted_ids: set[int] = set()
        if viewer["role"] == "administrator":
            permitted_ids = set(target_student_ids)
        elif viewer["role"] == "teacher":
            teaches_quiz_class = connection.execute(
                """
                SELECT 1 FROM quiz_classes qc JOIN classes c ON c.id = qc.class_id
                WHERE qc.quiz_id = ? AND c.teacher_id = ? LIMIT 1
                """,
                (quiz_id, viewer_id),
            ).fetchone()
            if teaches_quiz_class is None:
                raise PermissionError(
                    "You do not have permission to view this quiz leaderboard."
                )
            permitted_ids = {
                int(row["id"])
                for row in connection.execute(
                    """
                    SELECT DISTINCT u.id FROM quiz_classes qc
                    JOIN classes c ON c.id = qc.class_id
                    JOIN class_members cm ON cm.class_id = c.id
                    JOIN users u ON u.id = cm.user_id
                    WHERE qc.quiz_id = ? AND c.teacher_id = ?
                      AND u.role = 'student' AND u.is_active = 1
                      AND u.approval_status = 'approved'
                    """,
                    (quiz_id, viewer_id),
                )
            }
        else:
            viewer_is_participant = connection.execute(
                """
                SELECT 1 FROM quiz_classes qc
                JOIN class_members cm ON cm.class_id = qc.class_id
                WHERE qc.quiz_id = ? AND cm.user_id = ? LIMIT 1
                """,
                (quiz_id, viewer_id),
            ).fetchone()
            if viewer_is_participant is None:
                raise PermissionError(
                    "You do not have permission to view this quiz leaderboard."
                )
            permitted_ids = {
                int(row["id"])
                for row in connection.execute(
                    """
                    SELECT DISTINCT u.id FROM quiz_classes qc
                    JOIN class_members cm ON cm.class_id = qc.class_id
                    JOIN users u ON u.id = cm.user_id
                    WHERE qc.quiz_id = ? AND u.role = 'student'
                      AND u.is_active = 1 AND u.approval_status = 'approved'
                    """,
                    (quiz_id,),
                )
            }
        result = {}
        for target_id in dict.fromkeys(target_student_ids):
            if target_id not in permitted_ids:
                continue
            target = connection.execute(
                "SELECT role FROM users WHERE id = ? AND is_active = 1",
                (target_id,),
            ).fetchone()
            if target is None or target["role"] != "student":
                continue
            result[target_id] = _snapshot(connection, target_id)
        return result


def list_visible_students(viewer_id: int) -> list[dict[str, Any]]:
    with database.closing(database.get_connection()) as connection:
        viewer = _require_account(
            connection,
            viewer_id,
            ("administrator", "teacher", "activity_organizer", "student"),
        )
        if viewer["role"] == "administrator":
            rows = connection.execute(
                """
                SELECT id, full_name FROM users
                WHERE role = 'student' AND is_active = 1
                  AND approval_status = 'approved'
                ORDER BY full_name COLLATE NOCASE, id
                """
            )
        elif viewer["role"] == "teacher":
            rows = connection.execute(
                """
                SELECT DISTINCT u.id, u.full_name FROM users u
                JOIN class_members cm ON cm.user_id = u.id
                JOIN classes c ON c.id = cm.class_id
                WHERE c.teacher_id = ? AND u.role = 'student'
                  AND u.is_active = 1 AND u.approval_status = 'approved'
                ORDER BY u.full_name COLLATE NOCASE, u.id
                """,
                (viewer_id,),
            )
        elif viewer["role"] == "activity_organizer":
            rows = connection.execute(
                """
                SELECT DISTINCT u.id, u.full_name FROM users u
                JOIN event_members em ON em.user_id = u.id
                JOIN events e ON e.id = em.event_id
                WHERE e.organizer_id = ? AND e.can_view_characters = 1
                  AND u.role = 'student' AND u.is_active = 1
                  AND u.approval_status = 'approved'
                ORDER BY u.full_name COLLATE NOCASE, u.id
                """,
                (viewer_id,),
            )
        else:
            rows = connection.execute(
                "SELECT id, full_name FROM users WHERE id = ?", (viewer_id,)
            )
        return [{"id": int(row["id"]), "full_name": row["full_name"]} for row in rows]


def save_player_character(
    user_id: int, appearance: dict[str, str]
) -> dict[str, Any]:
    if not isinstance(appearance, dict) or set(appearance) != set(_CATEGORIES):
        raise ValueError("Choose one owned item for every character category.")
    if any(not isinstance(item_id, str) for item_id in appearance.values()):
        raise ValueError("Character item selections must be valid item IDs.")
    with database._write_connection() as connection:
        _ensure_player(connection, user_id)
        owned_ids = {
            row["item_id"]
            for row in connection.execute(
                "SELECT item_id FROM character_inventory WHERE user_id = ?",
                (user_id,),
            )
        }
        for category, item_id in appearance.items():
            item = connection.execute(
                """
                SELECT category, is_active FROM character_items WHERE id = ?
                """,
                (item_id,),
            ).fetchone()
            if item is None or item["category"] != category or item_id not in owned_ids:
                raise PermissionError(
                    f"The selected {category} item is not in this student's wardrobe."
                )
            if not item["is_active"] and item_id not in owned_ids:
                raise PermissionError("Inactive items cannot be equipped.")
            character_art.validate_asset_key(
                category,
                connection.execute(
                    "SELECT asset_key FROM character_items WHERE id = ?", (item_id,)
                ).fetchone()["asset_key"],
            )
        connection.execute(
            """
            UPDATE player_characters SET appearance_json = ?, updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ?
            """,
            (json.dumps(appearance, sort_keys=True), user_id),
        )
        return _snapshot(connection, user_id)


def reset_player_character(user_id: int) -> dict[str, Any]:
    with database._write_connection() as connection:
        _ensure_player(connection, user_id)
        connection.execute(
            """
            UPDATE player_characters SET appearance_json = ?, updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ?
            """,
            (_DEFAULT_JSON, user_id),
        )
        return _snapshot(connection, user_id)


def purchase_character_item(user_id: int, item_id: str) -> dict[str, Any]:
    with database._write_connection() as connection:
        _ensure_player(connection, user_id)
        _synchronize_unlocks(connection, user_id)
        item = connection.execute(
            """
            SELECT id, category, name, asset_key, cost_gp, unlock_type
            FROM character_items WHERE id = ? AND is_active = 1
            """,
            (item_id,),
        ).fetchone()
        if item is None:
            raise LookupError("Character item does not exist or is unavailable.")
        character_art.validate_asset_key(item["category"], item["asset_key"])
        if connection.execute(
            "SELECT 1 FROM character_inventory WHERE user_id = ? AND item_id = ?",
            (user_id, item_id),
        ).fetchone():
            return {"already_owned": True, "character": _snapshot(connection, user_id)}
        if item["unlock_type"] != "gp":
            raise PermissionError("This item is unlocked through a level or achievement.")
        profile = connection.execute(
            "SELECT total_gp, total_xp FROM player_profiles WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        balance = int(profile["total_gp"]) if profile else 0
        if balance < int(item["cost_gp"]):
            raise ValueError("Not enough GP to purchase this character item.")
        connection.execute(
            """
            INSERT INTO player_profiles (user_id, total_gp, total_xp, level)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                total_gp = excluded.total_gp,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                user_id,
                balance - int(item["cost_gp"]),
                int(profile["total_xp"]) if profile else 0,
                (int(profile["total_xp"]) // 100 + 1) if profile else 1,
            ),
        )
        connection.execute(
            """
            INSERT INTO character_inventory (user_id, item_id, acquired_via)
            VALUES (?, ?, 'purchase')
            """,
            (user_id, item_id),
        )
        connection.execute(
            """
            INSERT INTO character_item_history (
                user_id, item_id, action, cost_gp, details
            ) VALUES (?, ?, 'purchase', ?, 'Purchased with GP')
            """,
            (user_id, item_id, item["cost_gp"]),
        )
        return {"already_owned": False, "character": _snapshot(connection, user_id)}


def list_character_history(user_id: int) -> list[dict[str, Any]]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, user_id, ("student",))
        return [
            dict(row)
            for row in connection.execute(
                """
                SELECT h.action, h.cost_gp, h.details, h.created_at,
                       i.name AS item_name, i.category
                FROM character_item_history h
                JOIN character_items i ON i.id = h.item_id
                WHERE h.user_id = ?
                ORDER BY h.created_at DESC, h.id DESC
                LIMIT 100
                """,
                (user_id,),
            )
        ]


def list_character_catalog(administrator_id: int) -> list[dict[str, Any]]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, administrator_id, ("administrator",))
        return [
            dict(row)
            for row in connection.execute(
                """
                SELECT id, category, name, description, asset_key, cost_gp,
                       unlock_type, unlock_value, rarity, is_active, created_by
                FROM character_items
                ORDER BY category, name COLLATE NOCASE
                """
            )
        ]


def _validate_catalog_fields(
    category: str,
    item_id: str,
    name: str,
    description: str,
    cost_gp: int,
    unlock_type: str,
    unlock_value: str,
    allow_starter: bool = False,
) -> tuple[str, str, str]:
    if category not in _CATEGORIES:
        raise ValueError("Select a valid character category.")
    if not isinstance(item_id, str) or not _ITEM_ID_PATTERN.fullmatch(item_id):
        raise ValueError("Item IDs must use 2–60 lowercase letters, digits, _ or -.")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
        raise ValueError("Item names are required and must be 80 characters or fewer.")
    if not isinstance(description, str) or len(description.strip()) > 500:
        raise ValueError("Item descriptions must be 500 characters or fewer.")
    if not isinstance(cost_gp, int) or isinstance(cost_gp, bool) or cost_gp < 0:
        raise ValueError("Item price must be a non-negative whole number.")
    allowed_unlocks = {"gp", "level", "achievement"}
    if allow_starter:
        allowed_unlocks.add("starter")
    if unlock_type not in allowed_unlocks:
        raise ValueError("New items must unlock by GP, level, or achievement.")
    value = str(unlock_value).strip()
    if unlock_type == "gp":
        if cost_gp < 1:
            raise ValueError("GP items must have a price greater than zero.")
        value = ""
    elif unlock_type == "level":
        try:
            level = int(value)
        except ValueError as error:
            raise ValueError("Level unlocks need a whole-number level.") from error
        if level < 2:
            raise ValueError("Level unlocks must start at level 2 or higher.")
        value = str(level)
        cost_gp = 0
    elif unlock_type == "achievement":
        if not re.fullmatch(r"[a-z0-9_-]{1,60}", value):
            raise ValueError("Achievement unlocks need a valid badge key.")
        cost_gp = 0
    elif unlock_type == "starter":
        cost_gp = 0
        value = ""
    return name.strip(), description.strip(), value


def create_character_item(
    administrator_id: int,
    category: str,
    item_id: str,
    name: str,
    description: str,
    asset_key: str,
    cost_gp: int,
    unlock_type: str,
    unlock_value: str = "",
    rarity: str = "common",
    image_data: bytes | None = None,
) -> None:
    name, description, unlock_value = _validate_catalog_fields(
        category, item_id, name, description, cost_gp, unlock_type, unlock_value
    )
    if rarity not in {"common", "rare", "epic", "legendary"}:
        raise ValueError("Select a valid item rarity.")
    if image_data is not None:
        asset_key = f"custom_{item_id.replace('-', '_')}"
        character_art.validate_custom_layer(image_data)
    else:
        character_art.validate_asset_key(category, asset_key)
    saved_layer = (
        character_art.save_custom_layer(asset_key, image_data)
        if image_data is not None
        else None
    )
    try:
        with database._write_connection() as connection:
            _require_account(connection, administrator_id, ("administrator",))
            connection.execute(
                """
                INSERT INTO character_items (
                    id, category, name, description, asset_key, cost_gp,
                    unlock_type, unlock_value, rarity, created_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item_id,
                    category,
                    name,
                    description,
                    asset_key,
                    cost_gp,
                    unlock_type,
                    unlock_value,
                    rarity,
                    administrator_id,
                ),
            )
    except (sqlite3.Error, PermissionError, ValueError, OSError):
        if saved_layer is not None:
            saved_layer.unlink(missing_ok=True)
        raise


def update_character_item(
    administrator_id: int,
    item_id: str,
    name: str,
    description: str,
    cost_gp: int,
    unlock_type: str,
    unlock_value: str,
    rarity: str,
    is_active: bool,
) -> None:
    if not isinstance(is_active, bool):
        raise ValueError("Choose whether the catalog item is active.")
    if rarity not in {"common", "rare", "epic", "legendary"}:
        raise ValueError("Select a valid item rarity.")
    with database._write_connection() as connection:
        _require_account(connection, administrator_id, ("administrator",))
        item = connection.execute(
            "SELECT category FROM character_items WHERE id = ?", (item_id,)
        ).fetchone()
        if item is None:
            raise LookupError("Character item does not exist.")
        name, description, unlock_value = _validate_catalog_fields(
            item["category"],
            item_id,
            name,
            description,
            cost_gp,
            unlock_type,
            unlock_value,
            allow_starter=True,
        )
        cursor = connection.execute(
            """
            UPDATE character_items SET name = ?, description = ?, cost_gp = ?,
                unlock_type = ?, unlock_value = ?, rarity = ?, is_active = ?
            WHERE id = ?
            """,
            (
                name,
                description,
                cost_gp,
                unlock_type,
                unlock_value,
                rarity,
                int(is_active),
                item_id,
            ),
        )
        if cursor.rowcount != 1:
            raise LookupError("Character item does not exist.")


def category_labels() -> dict[str, str]:
    return dict(_CATEGORIES)


def default_appearance() -> dict[str, str]:
    return dict(_DEFAULT_APPEARANCE)
