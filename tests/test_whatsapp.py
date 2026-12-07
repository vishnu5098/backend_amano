import unittest

from api.whatsapp import _reply_for_message, _welcome_payload


class WhatsAppConversationTests(unittest.TestCase):
    def test_welcome_payload_has_exact_text_and_stable_buttons(self):
        interactive = _welcome_payload()["interactive"]

        self.assertEqual(
            interactive["body"]["text"],
            "Welcome to Amano Assurance! Please select your insurance requirement.",
        )
        self.assertEqual(
            [
                (button["reply"]["id"], button["reply"]["title"])
                for button in interactive["action"]["buttons"]
            ],
            [
                ("health_insurance", "Health Insurance"),
                ("life_insurance", "Life Insurance"),
                ("motor_insurance", "Motor Insurance"),
            ],
        )

    def test_menu_command_returns_options_again(self):
        for command in ("menu", "MENU"):
            with self.subTest(command=command):
                reply = _reply_for_message(
                    {
                        "from": "15551234567",
                        "type": "text",
                        "text": {"body": command},
                    }
                )

                self.assertEqual(reply, ("15551234567", _welcome_payload()))

    def test_button_replies_send_matching_acknowledgements(self):
        categories = (
            ("health_insurance", "Health Insurance"),
            ("life_insurance", "Life Insurance"),
            ("motor_insurance", "Motor Insurance"),
        )

        for button_id, category in categories:
            with self.subTest(category=category):
                reply = _reply_for_message(
                    {
                        "from": "15551234567",
                        "type": "interactive",
                        "interactive": {
                            "type": "button_reply",
                            "button_reply": {"id": button_id, "title": category},
                        },
                    }
                )

                self.assertEqual(
                    reply,
                    (
                        "15551234567",
                        {
                            "type": "text",
                            "text": {
                                "body": (
                                    f"Thank you for your interest in {category}. "
                                    "Our customer care team will contact you shortly."
                                )
                            },
                        },
                    ),
                )

    def test_unknown_button_reply_is_ignored(self):
        reply = _reply_for_message(
            {
                "from": "15551234567",
                "type": "interactive",
                "interactive": {
                    "type": "button_reply",
                    "button_reply": {"id": "unknown", "title": "Unknown"},
                },
            }
        )

        self.assertIsNone(reply)


if __name__ == "__main__":
    unittest.main()
