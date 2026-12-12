import unittest

from app.editor.vertical import EditError, layered_filter_graph


class LayeredFilterGraphTests(unittest.TestCase):
    def test_floating_blur_splits_gameplay_before_reuse(self):
        graph = layered_filter_graph(layout="floating", background="blur")
        self.assertIn("[0:v]split=2[bgsrc][gamesrc]", graph)
        self.assertIn("[bgsrc]scale=1080:1920", graph)
        self.assertIn("[gamesrc]scale=1080:1920", graph)
        self.assertIn("[1:v]scale=420:236[face]", graph)

    def test_split_layout_supports_solid_background_without_duplicate_input(self):
        graph = layered_filter_graph(layout="split", background="solid")
        self.assertIn("[0:v]split=1[gamesrc]", graph)
        self.assertIn("color=c=black:s=1080x1920[bg]", graph)
        self.assertIn("[gamesrc]scale=1080:1920", graph)
        self.assertIn("[1:v]scale=1080:960[face]", graph)

    def test_zoom_background_splits_input(self):
        graph = layered_filter_graph(background="zoom")
        self.assertIn("[0:v]split=2[bgsrc][gamesrc]", graph)

    def test_invalid_layout_is_rejected(self):
        with self.assertRaises(EditError):
            layered_filter_graph(layout="circular")


if __name__ == "__main__":
    unittest.main()
