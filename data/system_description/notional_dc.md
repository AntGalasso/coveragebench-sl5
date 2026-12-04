# Notional Frontier-AI Training Data Centre — System Description

This document describes a **notional, abstract** frontier-AI training data centre used
as the reference system for CoverageBench-SL5. It contains no operational details of
any real facility and is intended for threat-modeling and coverage evaluation only.

## Asset

- Model weights (frontier foundation model checkpoints, in training and at rest).
- Training data and curated datasets.
- Training code, configuration, and experiment metadata.
- Cryptographic keys and secrets protecting weights and data.
- Build and deployment pipelines for model artifacts.
- Inference endpoints exposing model capabilities.

## Trust boundaries

- Physical facility boundary: controlled-access site housing compute and storage.
- Network boundary: internal training fabric separated from corporate and public networks.
- Tenant/privilege boundary: distinction between operators, researchers, vendors, and automated services.
- Supply-chain boundary: third-party hardware, software, and data entering the system.
- Confidential-computing boundary: protected execution environments for weight access.

## Flussi dati

- Inbound: datasets and third-party code flow into the training environment.
- Internal: weights move between training, checkpointing, evaluation, and storage subsystems.
- Outbound: derived artifacts, logs, and (controlled) inference outputs leave the boundary.
- Key material: secrets transit between key management and consuming services.
- Telemetry: monitoring and audit streams flow to observability systems.

## Profilo attaccante nation-state

A highly resourced nation-state adversary with advanced cyber capabilities, long-term
persistence, and the ability to combine technical, physical, and human-intelligence
channels. The adversary targets model weights and training data for strategic
advantage, and may exploit supply-chain, insider, and physical avenues in addition
to network intrusions. Defenses are benchmarked against this top-tier capability
profile (SL5).