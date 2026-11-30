"""Supervised Fine-Tuning (SFT) with LoRA (PEFT) on SmolLM2-135M-Instruct."""

import torch
from peft import LoraConfig, TaskType, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL_NAME = "HuggingFaceTB/SmolLM2-135M-Instruct"
OUTPUT_DIR = "./lora_documind_adapter"

SAMPLE_DATASET = [
    {
        "instruction": "What is DocuMind Ops?",
        "response": "DocuMind Ops is an enterprise AI platform combining RAG, AI Agents, and LLMOps monitoring.",
    },
    {
        "instruction": "How does DocuMind Ops store chat history?",
        "response": "DocuMind Ops stores conversations, messages, and request logs in SQLite via SQLAlchemy.",
    },
]


def train_lora() -> None:
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    model = AutoModelForCausalLM.from_pretrained(MODEL_NAME)
    lora_config = LoraConfig(
        task_type=TaskType.CAUSAL_LM,
        r=8,
        lora_alpha=16,
        lora_dropout=0.05,
        target_modules=["q_proj", "v_proj"],
    )
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()

    optimizer = torch.optim.AdamW(model.parameters(), lr=2e-4)
    model.train()

    for epoch in range(3):
        for item in SAMPLE_DATASET:
            text = f"### Instruction:\n{item['instruction']}\n\n### Response:\n{item['response']}{tokenizer.eos_token}"
            inputs = tokenizer(text, return_tensors="pt", truncation=True, max_length=256)
            outputs = model(**inputs, labels=inputs["input_ids"])
            loss = outputs.loss
            loss.backward()
            optimizer.step()
            optimizer.zero_grad()
        print(f"Epoch {epoch + 1} | Loss: {loss.item():.4f}")

    model.save_pretrained(OUTPUT_DIR)
    print(f"Saved LoRA adapter to {OUTPUT_DIR}")


if __name__ == "__main__":
    train_lora()
