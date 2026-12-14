# Mechanistic interpretability in Study Studio

This sample contains the published curriculum and three saved Tutor turns from the Study Studio preview.

- [Restorable SQLite snapshot](studio-data.sql)
- [Learner and Tutor conversation](conversation.md)

## Course sequence

1. **Neural Networks and Next-Token Prediction** is the starting course.
2. **GPT-2 Small Internals** follows Neural Networks and Next-Token Prediction.
3. **Controlled Causal Experiments with TransformerLens** follows GPT-2 Small Internals.
4. **Activation Patching Metrics and Corruptions** follows Controlled Causal Experiments with TransformerLens.
5. **GPT-2 Small IOI Circuit Replication** follows Activation Patching Metrics and Corruptions, Controlled Causal Experiments with TransformerLens.

## Course syllabi

### Neural Networks and Next-Token Prediction

Use introductory linear algebra, calculus, and probability to follow a neural network's computations and explain how a prediction loss changes its weights.

- Affine layers, nonlinearities, and forward-pass shapes
- Vocabulary logits, softmax, and next-token cross-entropy
- Reverse-mode differentiation and gradient updates

**Learning objectives**

- Trace a numerical input through a small MLP and account for each intermediate shape.
- Explain how logits at a sequence position determine the loss for the observed next token.
- Use the chain rule to compute gradients and distinguish the backward pass from the subsequent parameter update.

**Readings**

- [Backpropagation](https://d2l.ai/chapter_multilayer-perceptrons/backprop.html)
- [Language Models](https://d2l.ai/chapter_recurrent-neural-networks/language-model.html)
- [TransformerLens Main Demo](https://transformerlensorg.github.io/TransformerLens/generated/demos/Main_Demo.html)

### GPT-2 Small Internals

Follow a next-token prediction through GPT-2 Small and map the computation to the activation tensors exposed by TransformerLens.

- Embeddings, residual updates, MLPs, layer normalization, and unembedding
- Causal attention, query-key patterns, and output-value contributions
- TransformerLens activation cache, hook locations, and tensor axes

**Learning objectives**

- Explain how embedding, block computations, and unembedding produce logits at a selected position.
- Distinguish where a head attends from what it writes to the residual stream.
- Map candidate intervention sites to TransformerLens hooks and the indices needed to access them.

**Readings**

- [A Mathematical Framework for Transformer Circuits](https://transformer-circuits.pub/2021/framework/index.html)
- [TransformerLens Main Demo](https://transformerlensorg.github.io/TransformerLens/generated/demos/Main_Demo.html)
- [The Hook System](https://transformerlensorg.github.io/TransformerLens/content/hook_system.html)

The transformer trace uses matrix shapes to follow block computations and next-token indexing to identify the output to explain.

### Controlled Causal Experiments with TransformerLens

Test a prediction about where clean activations restore a behavior on a matched corrupted prompt.

- Matched prompts, token alignment, and clean and corrupted baselines
- Cached clean activations and hook-based replacement
- Predicted recovery and comparison-site interventions

**Learning objectives**

- Construct matched prompts with a measurable difference in a fixed next-token preference.
- Use TransformerLens to replace a specified corrupted activation slice with its clean counterpart.
- Evaluate whether the intervention effect is larger where a proposed explanation predicts recovery.

**Readings**

- [The Hook System](https://transformerlensorg.github.io/TransformerLens/content/hook_system.html)
- [How to Use and Interpret Activation Patching](https://arxiv.org/html/2404.15255)
- [Towards Best Practices of Activation Patching in Language Models](https://arxiv.org/html/2309.16042)

Patching uses the hook and tensor axes to replace the intended activation slice while preserving other positions and heads.

### Activation Patching Metrics and Corruptions

Use Zhang and Nanda's study to examine how measurement and corruption choices affect the interpretation of patching results.

- Logit difference and target-token probability
- Symmetric token replacement and Gaussian noise corruption

**Learning objectives**

- Compare the two recovery metrics on the same baseline and patched outputs.
- Test whether recovery at the same sites changes across two corruption methods.

**Readings**

- [Towards Best Practices of Activation Patching in Language Models](https://arxiv.org/html/2309.16042)
- [How to Use and Interpret Activation Patching](https://arxiv.org/html/2404.15255)

The methods comparison reuses a matched intervention and its baseline runs so metric and corruption choices can be varied separately.

### GPT-2 Small IOI Circuit Replication

Reproduce a specific path-patching comparison from Wang et al. and test it on a single controlled change to the IOI template.

- IOI and ABC prompt distributions and answer logit difference
- Path patching from S-Inhibition Heads to Name Mover queries
- Paired IOI prompt-template variation under a fixed intervention

**Learning objectives**

- Prepare aligned IOI and ABC examples and establish the clean IOI behavior to be explained.
- Test the reported decrease in IOI logit difference when ABC activations are patched along S-Inhibition-to-Name-Mover-query paths.
- Determine whether the same head-to-query effect persists when one contextual word in the template changes.

**Readings**

- [Interpretability in the Wild: Indirect Object Identification in GPT-2 Small](https://arxiv.org/html/2211.00593)
- [The Hook System](https://transformerlensorg.github.io/TransformerLens/content/hook_system.html)
- [Towards Best Practices of Activation Patching in Language Models](https://arxiv.org/html/2309.16042)

The capstone uses a fixed logit-difference definition and a consistent replacement procedure across prompt conditions to make the two path-patching results comparable.

The capstone applies activation replacement and comparison-site reasoning to a specified sender-to-receiver path. The Wang et al. reading supplies the path-specific procedure.

## Restore the sample

From the repository root, use SQLite to load the snapshot into a new local database.

```sh
sqlite3 mechanistic-interpretability.db < agentic-learning-platform/demo-data/mechanistic-interpretability/studio-data.sql
```

Point the learner API at that database using `LEARNER_DB` and create a local account named `mech-interp-demo` in the private JSON file supplied through `LEARNER_ACCOUNTS`. Choose a new local password. Open `/study` and sign in to see the roadmap and resume the saved course. Configure a model-backed Tutor and web retrieval to continue studying this topic.

See the [runtime configuration](../../../devops/README.md) for model and search settings.
