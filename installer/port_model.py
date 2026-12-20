"""Offline Qwen2 decoder for the pinned NightCity Port Lite weights.

Only MLX Core and the tokenizer runtime are needed by the app. No remote code,
model hub clients, server processes, Python pickles or user-provided configs.
"""
from pathlib import Path

from port_prompt import SYSTEM


class Decoder:
    def __init__(self, folder, adapter, system=SYSTEM):
        import mlx.core as mx
        from tokenizers import Tokenizer

        self.mx = mx
        self.tokenizer = Tokenizer.from_file(str(Path(folder) / "tokenizer.json"))
        self.weights = mx.load(str(Path(folder) / "model.safetensors"))
        self.adapter = mx.load(str(adapter)) if adapter else {}
        if adapter and len(self.adapter) != 32:
            raise ValueError("Unexpected adapter dimensions")
        self.prefix = self._encode(f"<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n")
        self.cache = None

    def _encode(self, text):
        return self.tokenizer.encode(text, add_special_tokens=False).ids

    def _linear(self, name, x):
        w, a = self.weights, self.adapter
        y = self.mx.quantized_matmul(x, w[name + ".weight"], w[name + ".scales"], w[name + ".biases"],
                                    transpose=True, group_size=64, bits=4)
        if name + ".bias" in w:
            y = y + w[name + ".bias"]
        if name + ".lora_a" in a:
            delta = (x @ a[name + ".lora_a"]) @ a[name + ".lora_b"]
            y = y + (16.0 * delta).astype(x.dtype)
        return y

    def _forward(self, tokens, cache):
        mx, w = self.mx, self.weights
        ids = mx.array([tokens])
        emb = "model.embed_tokens"
        x = mx.dequantize(w[emb + ".weight"][ids], w[emb + ".scales"][ids],
                          w[emb + ".biases"][ids], group_size=64, bits=4)
        next_cache = []
        n = len(tokens)
        offset = cache[0][0].shape[2] if cache else 0
        for i in range(28):
            layer = f"model.layers.{i}."
            h = mx.fast.rms_norm(x, w[layer + "input_layernorm.weight"], 1e-6)
            attn = layer + "self_attn."
            q, k, v = [self._linear(attn + key + "_proj", h).reshape(1, n, heads, 128).transpose(0, 2, 1, 3)
                       for key, heads in (("q", 12), ("k", 2), ("v", 2))]
            q, k = [mx.fast.rope(t, 128, traditional=False, base=1000000.0, scale=1.0, offset=offset)
                    for t in (q, k)]
            if cache:
                k = mx.concatenate([cache[i][0], k], axis=2)
                v = mx.concatenate([cache[i][1], v], axis=2)
            next_cache.append((k, v))
            attended = mx.fast.scaled_dot_product_attention(q, k, v, scale=128 ** -0.5,
                                                             mask="causal" if n > 1 else None)
            x = x + self._linear(attn + "o_proj", attended.transpose(0, 2, 1, 3).reshape(1, n, -1))
            h = mx.fast.rms_norm(x, w[layer + "post_attention_layernorm.weight"], 1e-6)
            mlp = layer + "mlp."
            gate = self._linear(mlp + "gate_proj", h)
            x = x + self._linear(mlp + "down_proj", (gate * mx.sigmoid(gate)) * self._linear(mlp + "up_proj", h))
        h = mx.fast.rms_norm(x[:, -1:, :], w["model.norm.weight"], 1e-6)
        return self._linear(emb, h).argmax().item(), next_cache

    def predict(self, line):
        if not line or len(line) > 256 or "<|" in line or "\n" in line or "\r" in line:
            return "BLOCK"
        if self.cache is None:
            _, self.cache = self._forward(self.prefix, None)
        tokens = self._encode(line + "<|im_end|>\n<|im_start|>assistant\n")
        if len(tokens) > 100:
            return "BLOCK"
        cache = self.cache
        output = []
        for _ in range(64):
            token, cache = self._forward(tokens, cache)
            if token in (151643, 151645):
                return self.tokenizer.decode(output, skip_special_tokens=False).strip()
            output.append(token)
            tokens = [token]
        return "BLOCK"
