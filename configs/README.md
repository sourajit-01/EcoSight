# Training configuration

`unet-cpu.yaml` captures the measured U-Net run. It configures the seed, architecture, training chip size, sliding sampling stride, batch size, epoch count, stopping patience and learning rate. The run writes the resolved configuration to its metrics JSON.

For GPU training, install the PyTorch build matching the host and pass `--device cuda`. Keep the validation and test sites fixed when comparing backbones. When tuning, choose settings with the validation results and evaluate the final model once on the held-out site.
