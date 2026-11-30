from django.test import SimpleTestCase

from knowledge.services.chunking import split_markdown


class ChunkingTests(SimpleTestCase):
    def test_preserves_headings_lists_code_and_line_breaks(self):
        markdown = "# Title\n\nIntro line\n\n```\nprint('hi')\n```\n\n- keep\n- order\n"
        chunks = split_markdown(markdown, max_chars=5000)
        self.assertEqual("\n".join(chunk.text for chunk in chunks), markdown)
        self.assertTrue(any(chunk.heading == "Title" for chunk in chunks))
        self.assertTrue(any("print('hi')" in chunk.text for chunk in chunks))
        self.assertTrue(any("- keep" in chunk.text for chunk in chunks))
        self.assertEqual(chunks[0].start_line, 1)
        self.assertEqual(chunks[-1].end_line, len(markdown.split("\n")))

    def test_heading_inside_a_code_fence_is_not_a_section(self):
        markdown = "```\n# not a heading\n```\n"
        chunks = split_markdown(markdown)
        self.assertEqual(chunks[0].heading, "")
        self.assertIn("# not a heading", chunks[0].text)

    def test_oversized_text_is_split_without_dropping_characters(self):
        line = "alpha " * 40
        markdown = "\n".join([line.strip()] * 30)
        chunks = split_markdown(markdown, max_chars=400)
        self.assertGreater(len(chunks), 1)
        self.assertEqual("\n".join(chunk.text for chunk in chunks), markdown)
        for previous, current in zip(chunks, chunks[1:]):
            self.assertEqual(previous.end_line + 1, current.start_line)

    def test_passage_indexes_are_stable_for_the_same_text(self):
        markdown = "# One\n\nAlpha\n\n# Two\n\nBeta\n"
        first = split_markdown(markdown)
        second = split_markdown(markdown)
        self.assertEqual(
            [(chunk.index, chunk.start_line, chunk.end_line, chunk.heading) for chunk in first],
            [(chunk.index, chunk.start_line, chunk.end_line, chunk.heading) for chunk in second],
        )
