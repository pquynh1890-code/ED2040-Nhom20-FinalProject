from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import character_art
import character_service
import database
import quiz_service
import quest_service


class CharacterCreatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_database_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(self.temp_dir.name) / "eduquest_character.db"
        database.initialize_database()
        self.admin_id = self._create_user(
            "administrator", "admin@example.com", "Administrator"
        )
        self.teacher_id = self._create_user("teacher", "teacher@example.com", "Teacher")
        self.other_teacher_id = self._create_user(
            "teacher", "other-teacher@example.com", "Other Teacher"
        )
        self.organizer_id = self._create_user(
            "activity_organizer", "organizer@example.com", "Organizer"
        )
        self.student_id = self._create_user("student", "student@example.com", "Student")
        self.teammate_id = self._create_user(
            "student", "teammate@example.com", "Teammate"
        )
        self.outsider_id = self._create_user(
            "student", "outsider@example.com", "Outsider"
        )
        self.class_id = database.create_class(
            self.teacher_id, "Sinh học", "BIO101", "", "Sinh học", "2026-2027"
        )
        code = database.get_class(self.class_id, self.teacher_id)["join_code"]
        database.join_class(self.student_id, code)
        database.join_class(self.teammate_id, code)

    def tearDown(self) -> None:
        database.DATABASE_PATH = self.original_database_path
        self.temp_dir.cleanup()

    def _create_user(self, role: str, email: str, full_name: str) -> int:
        if not hasattr(self, "_admin_actor_id"):
            administrator_id = database.create_first_administrator(
                full_name, email, "test-password-hash"
            )
            if administrator_id is None:
                raise RuntimeError("The test administrator could not be created.")
            self._admin_actor_id = administrator_id
            return administrator_id
        return database.create_user(
            self._admin_actor_id, email, full_name, "test-password-hash", role
        )

    def _create_quiz(self) -> int:
        now = datetime.now(timezone.utc)
        return quiz_service.create_quiz(
            teacher_id=self.teacher_id,
            title="Quiz hồ sơ nhân vật",
            description="Kiểm tra huy hiệu",
            class_ids=[self.class_id],
            mode="arena",
            delivery_mode="assignment",
            starts_at=(now - timedelta(minutes=1)).isoformat(),
            closes_at=(now + timedelta(days=1)).isoformat(),
            duration_seconds=300,
            question_count=1,
            seconds_per_question=30,
            feedback_mode="immediate",
            xp_reward=0,
            gp_reward=0,
            max_attempts=1,
        )

    def test_character_is_persistent_and_only_one_per_student(self) -> None:
        with closing(database.get_connection()) as connection, connection:
            connection.execute(
                """
                INSERT INTO player_profiles (user_id, total_xp, total_gp, level)
                VALUES (?, 0, 100, 1)
                """,
                (self.student_id,),
            )
        character = character_service.get_player_character(self.student_id)
        character_service.purchase_character_item(self.student_id, "face_heart")
        updated = dict(character["appearance"])
        updated["face"] = "face_heart"
        character_service.save_player_character(self.student_id, updated)

        database.initialize_database()
        reloaded = character_service.get_player_character(self.student_id)
        self.assertEqual(reloaded["appearance"], updated)
        with closing(database.get_connection()) as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM player_characters WHERE user_id = ?",
                (self.student_id,),
            ).fetchone()[0]
        self.assertEqual(count, 1)

    def test_purchase_is_atomic_idempotent_and_requires_owned_items(self) -> None:
        with closing(database.get_connection()) as connection, connection:
            connection.execute(
                """
                INSERT INTO player_profiles (user_id, total_xp, total_gp, level)
                VALUES (?, 0, 100, 1)
                """,
                (self.student_id,),
            )
        character = character_service.get_player_character(self.student_id)
        appearance = dict(character["appearance"])
        appearance["eyes"] = "eyes_soft"
        with self.assertRaises(PermissionError):
            character_service.save_player_character(self.student_id, appearance)

        purchased = character_service.purchase_character_item(
            self.student_id, "eyes_soft"
        )
        self.assertFalse(purchased["already_owned"])
        self.assertEqual(purchased["character"]["total_gp"], 65)
        repeated = character_service.purchase_character_item(
            self.student_id, "eyes_soft"
        )
        self.assertTrue(repeated["already_owned"])
        self.assertEqual(repeated["character"]["total_gp"], 65)
        history = character_service.list_character_history(self.student_id)
        self.assertEqual(
            sum(row["action"] == "purchase" and row["item_name"] == "Mắt dịu dàng" for row in history),
            1,
        )

        with closing(database.get_connection()) as connection, connection:
            connection.execute(
                "UPDATE player_profiles SET total_gp = 20 WHERE user_id = ?",
                (self.student_id,),
            )
        with self.assertRaisesRegex(ValueError, "Not enough GP"):
            character_service.purchase_character_item(self.student_id, "style_mage")
        self.assertEqual(
            character_service.get_player_character(self.student_id)["total_gp"], 20
        )

    def test_level_and_quiz_achievements_unlock_items(self) -> None:
        with closing(database.get_connection()) as connection, connection:
            connection.execute(
                """
                INSERT INTO player_profiles (user_id, total_xp, total_gp, level)
                VALUES (?, 300, 0, 4)
                """,
                (self.student_id,),
            )
        level_character = character_service.get_player_character(self.student_id)
        owned = {item["id"] for item in level_character["items"] if item["owned"]}
        self.assertIn("style_knight", owned)
        self.assertIn("top_armor", owned)
        self.assertEqual(
            sum(row["item_name"] == "Giáp vàng" for row in character_service.list_character_history(self.student_id)),
            1,
        )

        quiz_id = self._create_quiz()
        question_id = quiz_service.add_question(
            self.teacher_id,
            quiz_id,
            "Câu hỏi huy hiệu",
            "single",
            "A | Đúng\nB | Sai",
            "A",
            "",
            10,
        )
        quiz_service.publish_quiz(self.teacher_id, quiz_id)
        attempt_id = quiz_service.start_attempt(self.student_id, quiz_id)
        quiz_service.submit_answer(
            self.student_id, attempt_id, question_id, "A"
        )
        badge_character = character_service.get_player_character(self.student_id)
        owned = {item["id"] for item in badge_character["items"] if item["owned"]}
        self.assertIn("mouth_cat", owned)
        self.assertIn("accessory_star", owned)

    def test_view_permissions_are_scoped_and_event_permission_is_explicit(self) -> None:
        self.assertEqual(
            {row["id"] for row in character_service.list_visible_students(self.teacher_id)},
            {self.student_id, self.teammate_id},
        )
        with self.assertRaises(PermissionError):
            character_service.get_character_for_viewer(
                self.teacher_id, self.outsider_id
            )
        with self.assertRaises(PermissionError):
            character_service.get_character_for_viewer(
                self.student_id, self.teammate_id
            )

        event_id = quest_service.create_event(
            self.admin_id,
            "Sự kiện nhân vật",
            "",
            self.organizer_id,
            True,
            True,
            False,
            True,
        )
        with closing(database.get_connection()) as connection:
            event = connection.execute(
                "SELECT join_code FROM events WHERE id = ?", (event_id,)
            ).fetchone()
        quest_service.join_event(self.student_id, event["join_code"])
        self.assertEqual(
            [row["id"] for row in character_service.list_visible_students(self.organizer_id)],
            [self.student_id],
        )
        character_service.get_character_for_viewer(
            self.organizer_id, self.student_id
        )
        with self.assertRaises(PermissionError):
            character_service.get_character_for_viewer(
                self.organizer_id, self.outsider_id
            )

        quest_service.update_event_permissions(
            self.admin_id, event_id, True, True, False, "open"
        )
        self.assertEqual(
            [row["id"] for row in character_service.list_visible_students(self.organizer_id)],
            [self.student_id],
        )

    def test_quiz_leaderboard_character_access_is_limited_to_quiz_class(self) -> None:
        quiz_id = self._create_quiz()
        visible = character_service.list_quiz_participant_characters(
            self.student_id,
            quiz_id,
            [self.student_id, self.teammate_id, self.outsider_id],
        )
        self.assertEqual(set(visible), {self.student_id, self.teammate_id})
        with self.assertRaises(PermissionError):
            character_service.list_quiz_participant_characters(
                self.other_teacher_id, quiz_id, [self.student_id]
            )

    def test_only_administrator_can_manage_the_character_catalog(self) -> None:
        with self.assertRaises(PermissionError):
            character_service.create_character_item(
                self.student_id,
                "hat",
                "hat_test",
                "Test hat",
                "",
                "hat_wizard",
                40,
                "gp",
            )
        character_service.create_character_item(
            self.admin_id,
            "hat",
            "hat_test",
            "Test hat",
            "",
            "hat_wizard",
            40,
            "gp",
        )
        self.assertIn(
            "hat_test",
            {item["id"] for item in character_service.list_character_catalog(self.admin_id)},
        )

    def test_preview_composes_shared_layers_and_validates_admin_uploads(self) -> None:
        image_bytes = character_art.render_character_png(
            character_service.default_appearance()
        )
        with Image.open(BytesIO(image_bytes)) as preview:
            self.assertEqual(preview.format, "PNG")
            self.assertEqual(preview.mode, "RGBA")
            self.assertEqual(preview.size, character_art.IMAGE_SIZE)

        invalid = BytesIO()
        Image.new("RGB", character_art.IMAGE_SIZE, "white").save(
            invalid, format="PNG"
        )
        with self.assertRaisesRegex(ValueError, "transparent RGBA"):
            character_art.validate_custom_layer(invalid.getvalue())

        upload = BytesIO()
        Image.new("RGBA", character_art.IMAGE_SIZE, (0, 0, 0, 0)).save(
            upload, format="PNG"
        )
        layer_directory = Path(self.temp_dir.name) / "uploaded-layers"
        with patch.object(character_art, "_ASSET_DIRECTORY", layer_directory):
            character_service.create_character_item(
                self.admin_id,
                "hat",
                "hat_custom_test",
                "Mũ thử nghiệm",
                "",
                "hat_wizard",
                40,
                "gp",
                image_data=upload.getvalue(),
            )
            self.assertTrue(
                (layer_directory / "custom_hat_custom_test.png").is_file()
            )

    def test_expanded_catalog_has_real_layers_and_distinct_outfits(self) -> None:
        character = character_service.get_player_character(self.student_id)
        minimum_counts = {
            "skin": 6,
            "face": 5,
            "eyes": 6,
            "mouth": 6,
            "expression": 5,
            "hair": 10,
            "hair_color": 8,
            "top": 10,
            "bottom": 8,
            "shoes": 8,
        }
        counts = {
            category: sum(
                item["category"] == category for item in character["items"]
            )
            for category in minimum_counts
        }
        for category, minimum in minimum_counts.items():
            self.assertGreaterEqual(counts[category], minimum, category)
        for item in character["items"]:
            character_art.validate_asset_key(item["category"], item["asset_key"])

        outfit_options = (
            {
                "style": "style_explorer",
                "top": "top_tunic",
                "bottom": "bottom_trousers",
                "shoes": "shoes_boots",
            },
            {
                "style": "style_scholar",
                "top": "top_school_blazer",
                "bottom": "bottom_skirt",
                "shoes": "shoes_loafers",
            },
            {
                "style": "style_mage",
                "top": "top_robe",
                "bottom": "bottom_long_skirt",
                "shoes": "shoes_mage_boots",
            },
            {
                "style": "style_explorer",
                "top": "top_sports_jersey",
                "bottom": "bottom_shorts",
                "shoes": "shoes_sneakers",
            },
            {
                "style": "style_explorer",
                "top": "top_hoodie",
                "bottom": "bottom_joggers",
                "shoes": "shoes_high_tops",
            },
        )
        previews = []
        for outfit in outfit_options:
            appearance = character_service.default_appearance()
            appearance.update(outfit)
            preview_bytes = character_art.render_character_png(appearance)
            with Image.open(BytesIO(preview_bytes)) as preview:
                self.assertEqual(preview.mode, "RGBA")
                self.assertEqual(preview.size, (384, 512))
            previews.append(preview_bytes)
        self.assertEqual(len(set(previews)), 5)

        base_appearance = character_service.default_appearance()
        base_preview = character_art.render_character_png(base_appearance)
        for category, item_id in {
            "hair": "hair_ponytail",
            "top": "top_hoodie",
            "bottom": "bottom_skirt",
            "shoes": "shoes_sneakers",
            "accessory": "accessory_charm",
            "weapon": "weapon_sword_shield",
            "effect": "effect_arcane",
            "armor": "armor_plate",
            "gloves": "gloves_gauntlets",
            "belt": "belt_warrior",
        }.items():
            with self.subTest(category=category):
                appearance = dict(base_appearance)
                appearance[category] = item_id
                self.assertNotEqual(
                    character_art.render_character_png(appearance), base_preview
                )

    def test_fantasy_class_presets_render_distinctly_and_save_all_equipment(self) -> None:
        from pages.modules.rpg import _CLASS_PRESETS

        character = character_service.get_player_character(self.student_id)
        owned_ids = {item["id"] for item in character["items"] if item["owned"]}
        self.assertEqual(len(_CLASS_PRESETS), 4)
        rendered_presets = []
        for preset in _CLASS_PRESETS:
            with self.subTest(preset=preset["id"]):
                self.assertTrue(set(preset["appearance"].values()).issubset(owned_ids))
                appearance = dict(character["appearance"])
                appearance.update(preset["appearance"])
                png = character_art.render_character_png(appearance)
                with Image.open(BytesIO(png)) as image:
                    self.assertEqual(image.mode, "RGBA")
                    self.assertEqual(image.size, character_art.IMAGE_SIZE)
                rendered_presets.append(png)

        self.assertEqual(len(set(rendered_presets)), 4)
        healer = dict(character["appearance"])
        healer.update(_CLASS_PRESETS[-1]["appearance"])
        saved = character_service.save_player_character(self.student_id, healer)
        self.assertEqual(saved["appearance"], healer)
        self.assertEqual(
            character_service.get_player_character(self.student_id)["appearance"],
            healer,
        )

        stage_small = character_art.render_character_stage_png(healer, zoom=0.8)
        stage_large = character_art.render_character_stage_png(healer, zoom=1.2)
        self.assertNotEqual(stage_small, stage_large)
        with Image.open(BytesIO(stage_large)) as stage:
            self.assertEqual(stage.size, (576, 704))

    def test_legacy_appearance_keeps_choices_and_fills_new_categories(self) -> None:
        character = character_service.get_player_character(self.student_id)
        legacy_appearance = {
            key: value
            for key, value in character["appearance"].items()
            if key not in {
                "expression", "necklace", "wings", "hair_accessory", "armor",
                "gloves", "belt", "weapon", "effect",
            }
        }
        legacy_appearance["face"] = "face_heart"
        legacy_appearance["hair"] = "hair_braid"
        with closing(database.get_connection()) as connection, connection:
            connection.execute(
                "UPDATE player_characters SET appearance_json = ? WHERE user_id = ?",
                (json.dumps(legacy_appearance), self.student_id),
            )

        migrated = character_service.get_player_character(self.student_id)
        defaults = character_service.default_appearance()
        self.assertEqual(migrated["appearance"]["face"], "face_heart")
        self.assertEqual(migrated["appearance"]["hair"], "hair_braid")
        for category in {
            "expression", "necklace", "wings", "hair_accessory", "armor",
            "gloves", "belt", "weapon", "effect",
        }:
            self.assertEqual(
                migrated["appearance"][category], defaults[category]
            )
        character_art.render_character_png(migrated["appearance"])

    def test_creator_ui_try_on_is_a_draft_until_saved(self) -> None:
        import auth_service
        from streamlit.testing.v1 import AppTest

        script = """
import streamlit as st
import auth_service
from pages.modules.rpg import _render_student_creator

user = auth_service.get_current_user(
    st.session_state[auth_service.SESSION_USER_ID_KEY]
)
_render_student_creator(user)
"""
        app = AppTest.from_string(script)
        app.session_state[auth_service.SESSION_USER_ID_KEY] = self.student_id
        app.run(timeout=30)
        self.assertFalse(app.exception, app.exception)
        self.assertIsNotNone(app.get_by_key("character_creator_tabs"))

        draft_key = f"character_draft_{self.student_id}"
        app.button(key=f"character_try_{self.student_id}_skin_amber").click().run(
            timeout=30
        )
        self.assertFalse(app.exception, app.exception)
        self.assertEqual(app.session_state[draft_key]["skin"], "skin_amber")
        self.assertEqual(
            character_service.get_player_character(self.student_id)["appearance"]["skin"],
            "skin_peach",
        )

        app.button(key=f"character_save_button_{self.student_id}").click().run(
            timeout=30
        )
        self.assertFalse(app.exception, app.exception)
        self.assertEqual(
            character_service.get_player_character(self.student_id)["appearance"]["skin"],
            "skin_amber",
        )

        app.button(key=f"character_preset_{self.student_id}_mage").click().run(
            timeout=30
        )
        self.assertFalse(app.exception, app.exception)
        from pages.modules.rpg import _CLASS_PRESETS

        for category, item_id in _CLASS_PRESETS[1]["appearance"].items():
            self.assertEqual(app.session_state[draft_key][category], item_id)
        app.button(key=f"character_save_button_{self.student_id}").click().run(
            timeout=30
        )
        self.assertFalse(app.exception, app.exception)
        saved_appearance = character_service.get_player_character(
            self.student_id
        )["appearance"]
        self.assertEqual(saved_appearance["weapon"], "weapon_mage_staff")

        app.button(key=f"character_random_button_{self.student_id}").click().run(
            timeout=30
        )
        self.assertFalse(app.exception, app.exception)
        randomized = app.session_state[draft_key]
        owned_by_category = {}
        for item in character_service.get_player_character(self.student_id)["items"]:
            if item["owned"]:
                owned_by_category.setdefault(item["category"], set()).add(item["id"])
        self.assertEqual(
            set(randomized), set(character_service.category_labels())
        )
        for category, item_id in randomized.items():
            self.assertIn(item_id, owned_by_category[category])
        self.assertIn(
            (randomized["top"], randomized["bottom"], randomized["shoes"]),
            {
                (
                    preset["appearance"]["top"],
                    preset["appearance"]["bottom"],
                    preset["appearance"]["shoes"],
                )
                for preset in _CLASS_PRESETS
            },
        )
        self.assertEqual(
            character_service.get_player_character(self.student_id)["appearance"]["skin"],
            "skin_amber",
        )


if __name__ == "__main__":
    unittest.main()
