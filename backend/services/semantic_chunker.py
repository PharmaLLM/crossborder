import re

from loguru import logger
from utils.embedding import get_embeddings


DEFAULT_CHUNK_SIZE = 800
MIN_CHUNK_SIZE = 100
SEMANTIC_SIMILARITY_THRESHOLD = 0.5


class SemanticChunker:

    _SENTENCE_PATTERN = re.compile(r'[^。！？.!?\n]+[。！？.!?\n]?')
    _HEADER_PATTERN = re.compile(r'^(#{1,6})\s+(.+)$', re.MULTILINE)
    _TABLE_PATTERN = re.compile(r'\|.*\|.*\n(\|[-:]+[-| :]+\n)?(\|.*\|\n)*')
    _LIST_PATTERN = re.compile(r'^[\s]*[-*•]\s+.+$', re.MULTILINE)

    def chunk(self, text: str, strategy: str = "auto", chunk_size: int = DEFAULT_CHUNK_SIZE) -> list[str]:
        if not text or not text.strip():
            return []

        if strategy == "markdown":
            return self._chunk_by_markdown_headers(text, chunk_size)
        elif strategy == "semantic":
            return self._chunk_by_semantic_similarity(text, chunk_size)
        elif strategy == "fixed":
            return self._chunk_fixed(text, chunk_size)
        elif strategy == "auto":
            detected = self._detect_structure(text)
            if detected == "markdown":
                return self._chunk_by_markdown_headers(text, chunk_size)
            elif detected == "plain":
                return self._chunk_by_semantic_similarity(text, chunk_size)
            else:
                return self._chunk_fixed(text, chunk_size)

        return self._chunk_fixed(text, chunk_size)

    def _chunk_by_markdown_headers(self, text: str, chunk_size: int) -> list[str]:
        headers = list(self._HEADER_PATTERN.finditer(text))
        if not headers:
            return self._chunk_fixed(text, chunk_size)

        sections = []
        for i, match in enumerate(headers):
            start = match.start()
            end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
            header_line = match.group(0).strip()
            section_content = text[start:end].strip()
            sections.append((header_line, section_content))

        chunks = []
        current_chunk = ""
        current_header = ""

        for header_line, section_content in sections:
            if len(section_content) <= chunk_size:
                if len(current_chunk) + len(section_content) + 1 <= chunk_size:
                    if current_chunk:
                        current_chunk += "\n\n" + section_content
                    else:
                        current_chunk = section_content
                else:
                    if current_chunk:
                        chunks.append(current_chunk)
                    current_chunk = section_content
            else:
                if current_chunk:
                    chunks.append(current_chunk)
                    current_chunk = ""

                sub_chunks = self._split_at_paragraph_boundaries(section_content, chunk_size)
                for j, sub in enumerate(sub_chunks):
                    if j == 0:
                        chunks.append(sub)
                    else:
                        if len(sub) + 1 <= chunk_size:
                            chunks.append(sub)
                        else:
                            chunks.append(sub)

        if current_chunk:
            chunks.append(current_chunk)

        return [c for c in chunks if c.strip()]

    def _chunk_by_semantic_similarity(self, text: str, chunk_size: int) -> list[str]:
        sentences = self._split_into_sentences(text)
        if len(sentences) <= 1:
            return [text] if text.strip() else []

        if len(sentences) <= 3:
            return [text]

        try:
            embeddings = get_embeddings(sentences)
        except Exception as e:
            logger.warning(f"Embedding failed for semantic chunking, falling back to fixed: {e}")
            return self._chunk_fixed(text, chunk_size)

        if len(embeddings) != len(sentences):
            raise ValueError(f"Embeddings length {len(embeddings)} != sentences length {len(sentences)}")

        groups = []
        current_group = [0]

        for i in range(1, len(sentences)):
            sim = self._cosine_similarity(embeddings[i - 1], embeddings[i])
            if sim > SEMANTIC_SIMILARITY_THRESHOLD:
                current_group.append(i)
            else:
                groups.append(current_group)
                current_group = [i]

        groups.append(current_group)

        chunks = []
        current_text = ""

        for group in groups:
            group_text = "".join(sentences[i] for i in group)
            if len(current_text) + len(group_text) <= chunk_size:
                current_text += group_text
            else:
                if current_text:
                    chunks.append(current_text)
                if len(group_text) > chunk_size:
                    sub_chunks = self._split_long_group(sentences, group, embeddings, chunk_size)
                    chunks.extend(sub_chunks)
                    current_text = ""
                else:
                    current_text = group_text

        if current_text:
            chunks.append(current_text)

        return [c for c in chunks if c.strip()]

    def _chunk_fixed(self, text: str, chunk_size: int) -> list[str]:
        if len(text) <= chunk_size:
            return [text] if text.strip() else []

        paragraphs = text.split("\n\n")
        chunks = []
        current_chunk = ""

        for para in paragraphs:
            if not para.strip():
                continue

            if len(current_chunk) + len(para) + 2 <= chunk_size:
                if current_chunk:
                    current_chunk += "\n\n" + para
                else:
                    current_chunk = para
            else:
                if current_chunk:
                    chunks.append(current_chunk)

                if len(para) <= chunk_size:
                    current_chunk = para
                else:
                    sentences = self._split_into_sentences(para)
                    for sent in sentences:
                        if len(current_chunk) + len(sent) <= chunk_size:
                            current_chunk += sent
                        else:
                            if current_chunk:
                                chunks.append(current_chunk)
                            current_chunk = sent

        if current_chunk:
            chunks.append(current_chunk)

        return [c for c in chunks if c.strip()]

    def _detect_structure(self, text: str) -> str:
        if self._HEADER_PATTERN.search(text):
            return "markdown"
        if self._TABLE_PATTERN.search(text):
            return "table"
        if self._LIST_PATTERN.search(text):
            return "list"
        return "plain"

    def _split_into_sentences(self, text: str) -> list[str]:
        sentences = self._SENTENCE_PATTERN.findall(text)
        return [s.strip() for s in sentences if s.strip()]

    def _split_at_paragraph_boundaries(self, text: str, chunk_size: int) -> list[str]:
        paragraphs = text.split("\n\n")
        chunks = []
        current = ""

        for para in paragraphs:
            if not para.strip():
                continue
            if len(current) + len(para) + 2 <= chunk_size:
                if current:
                    current += "\n\n" + para
                else:
                    current = para
            else:
                if current:
                    chunks.append(current)
                current = para

        if current:
            chunks.append(current)

        return [c for c in chunks if c.strip()]

    def _split_long_group(
        self, sentences: list[str], group: list[int], embeddings: list, chunk_size: int
    ) -> list[str]:
        if len(group) <= 1:
            text = "".join(sentences[i] for i in group)
            return [text] if text.strip() else []

        min_sim = float("inf")
        min_idx = group[0]

        for k in range(len(group) - 1):
            i = group[k]
            j = group[k + 1]
            sim = self._cosine_similarity(embeddings[i], embeddings[j])
            if sim < min_sim:
                min_sim = sim
                min_idx = k

        left = group[: min_idx + 1]
        right = group[min_idx + 1 :]

        left_text = "".join(sentences[i] for i in left)
        right_text = "".join(sentences[i] for i in right)

        result = []
        if len(left_text) <= chunk_size:
            result.append(left_text)
        else:
            result.extend(self._split_at_paragraph_boundaries(left_text, chunk_size))

        if len(right_text) <= chunk_size:
            result.append(right_text)
        else:
            result.extend(self._split_at_paragraph_boundaries(right_text, chunk_size))

        return [c for c in result if c.strip()]

    @staticmethod
    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        if len(a) != len(b):
            raise ValueError(f"Vector dimension mismatch: {len(a)} vs {len(b)}")
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = sum(x * x for x in a) ** 0.5
        norm_b = sum(x * x for x in b) ** 0.5
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)
