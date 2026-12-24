"""Check that one crash is read the same way in every log format. Ollama is not needed.

    python -m unittest
"""
import unittest

from answer import look_at
from search import key_lines

HEAD = "2026-12-24 09:14:02.118  9120-9120  AndroidRuntime          com.example.shop         E  "
CRASH = """FATAL EXCEPTION: main
Process: com.example.shop, PID: 9120
java.lang.RuntimeException: Unable to start activity: java.lang.NullPointerException: null object
\tat android.app.ActivityThread.performLaunchActivity(ActivityThread.java:3645)
\tat android.os.Looper.loop(Looper.java:294)
Caused by: java.lang.NullPointerException: null object
\tat retrofit2.OkHttpCall.parse(OkHttpCall.java:243)
\tat com.example.shop.OrderActivity.onCreate(OrderActivity.kt:41)""".split("\n")

FORMATS = {
    "plain": "\n".join(CRASH),
    "adb logcat": "\n".join("12-24 09:14:02.118  9120  9120 E AndroidRuntime: " + line for line in CRASH),
    "adb logcat brief": "\n".join("E/AndroidRuntime( 9120): " + line for line in CRASH),
    "Android Studio, indented": HEAD + ("\n" + " " * len(HEAD)).join(CRASH),
    "Android Studio, every line": "\n".join(HEAD + line for line in CRASH),
    "older Android Studio": "\n".join(
        "2020-12-24 09:14:02.118 9120-9120/com.example.shop E/AndroidRuntime: " + line for line in CRASH
    ),
}
PLAY_CONSOLE = """Exception java.lang.RuntimeException: Unable to start activity
  at android.app.ActivityThread.performLaunchActivity (ActivityThread.java:3645)
Caused by java.lang.NullPointerException: null object
  at retrofit2.OkHttpCall.parse (OkHttpCall.java:243)
  at com.example.shop.OrderActivity.onCreate (OrderActivity.kt:41)"""


class FormatTest(unittest.TestCase):
    def test_same_key_lines(self):
        for name, text in FORMATS.items():
            with self.subTest(name):
                self.assertEqual(key_lines(text), key_lines(FORMATS["plain"]))

    def test_finds_app_code(self):
        for name, text in {**FORMATS, "Play Console": PLAY_CONSOLE}.items():
            with self.subTest(name):
                self.assertEqual(look_at(text), "OrderActivity.kt:41 in OrderActivity.onCreate()")


if __name__ == "__main__":
    unittest.main()
