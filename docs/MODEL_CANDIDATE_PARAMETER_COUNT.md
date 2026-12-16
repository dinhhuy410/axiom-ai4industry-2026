# Candidate model identity (no promotion)

Publisher config: https://huggingface.co/Qwen/Qwen3-4B/raw/main/config.json

Hidden 2560, vocabulary 151936, tied embeddings, 36 layers, 32 query heads, 8 KV heads, head dim 128, intermediate 9728, attention bias false. Qwen3 Q/K RMSNorm weights each head_dim=128. Parameter calculation: vocab*hidden + 36*(hidden*4096 + 2*hidden*1024 + 4096*hidden + 3*hidden*9728 + 2*hidden + 2*128) + hidden = 4,022,468,096 (below 7B). Official card rounds to 4.0B. Artifact identity pinned separately to SHA256 from official GGUF revision. No old manifest promotion or license approval implied.
