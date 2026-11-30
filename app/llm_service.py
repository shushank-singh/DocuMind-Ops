import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL_NAME = "HuggingFaceTB/SmolLM2-135M-Instruct"
SYSTEM_PROMPT = "You are DocuMind Ops, a helpful and concise AI assistant."


class LLMService:
    """Wraps a Hugging Face decoder-only Transformer for local chat inference."""

    def __init__(self, model_name: str = MODEL_NAME):
        self.model_name = model_name
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.tokenizer = None
        self.model = None

    def load(self) -> None:
        """Lazy-load tokenizer and model on first use."""
        if self.model is not None:
            return
        self.tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_name,
            dtype=torch.float16 if self.device == "cuda" else torch.float32,
        ).to(self.device)
        self.model.eval()

    def generate_reply(
        self,
        history: list[dict[str, str]],
        temperature: float = 0.7,
        top_p: float = 0.9,
        top_k: int = 50,
        max_new_tokens: int = 150,
    ) -> dict:
        """Generate an assistant reply and return text + token usage stats."""
        self.load()

        messages = [{"role": "system", "content": SYSTEM_PROMPT}, *history]
        prompt_text = self.tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )

        inputs = self.tokenizer(prompt_text, return_tensors="pt").to(self.device)
        input_tokens = inputs["input_ids"].shape[1]

        do_sample = temperature > 0.0
        with torch.no_grad():
            output_ids = self.model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                do_sample=do_sample,
                temperature=temperature if do_sample else None,
                top_p=top_p if do_sample else None,
                top_k=top_k if do_sample else None,
                pad_token_id=self.tokenizer.eos_token_id,
            )

        new_token_ids = output_ids[0][input_tokens:]
        output_tokens = len(new_token_ids)
        reply_text = self.tokenizer.decode(new_token_ids, skip_special_tokens=True).strip()

        return {
            "reply": reply_text or "(Empty response)",
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
        }


llm_service = LLMService()
