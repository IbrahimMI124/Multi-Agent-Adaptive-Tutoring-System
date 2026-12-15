-- Mechanistic interpretability Study Studio export

PRAGMA foreign_keys = ON;

BEGIN TRANSACTION;

CREATE TABLE IF NOT EXISTS learner_sessions (
    token_digest TEXT PRIMARY KEY NOT NULL,
    learner_id TEXT NOT NULL,
    expires_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS goal_previews (
    learner_id TEXT NOT NULL,
    preview_id TEXT NOT NULL,
    preview_json TEXT NOT NULL,
    PRIMARY KEY (learner_id, preview_id)
);

CREATE TABLE IF NOT EXISTS curricula (
    learner_id TEXT NOT NULL,
    version INTEGER NOT NULL CHECK (version > 0),
    preview_id TEXT NOT NULL,
    proposal_json TEXT NOT NULL,
    active INTEGER NOT NULL CHECK (active IN (0, 1)),
    PRIMARY KEY (learner_id, version),
    FOREIGN KEY (learner_id, preview_id) REFERENCES goal_previews (learner_id, preview_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS one_active_curriculum
ON curricula (learner_id) WHERE active = 1;

CREATE TABLE IF NOT EXISTS curriculum_revisions (
    learner_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    previous_version INTEGER NOT NULL,
    reason TEXT NOT NULL,
    rationale TEXT NOT NULL,
    PRIMARY KEY (learner_id, version),
    FOREIGN KEY (learner_id, version) REFERENCES curricula (learner_id, version),
    FOREIGN KEY (learner_id, previous_version) REFERENCES curricula (learner_id, version)
);

CREATE TABLE IF NOT EXISTS study_sessions (
    learner_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    course_id TEXT NOT NULL,
    session_json TEXT NOT NULL,
    PRIMARY KEY (learner_id, session_id),
    UNIQUE (learner_id, version, course_id),
    FOREIGN KEY (learner_id, version) REFERENCES curricula (learner_id, version)
);

CREATE TABLE IF NOT EXISTS assessment_series (
    learner_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    course_id TEXT NOT NULL,
    series_json TEXT NOT NULL,
    PRIMARY KEY (learner_id, version, course_id),
    FOREIGN KEY (learner_id, version) REFERENCES curricula (learner_id, version)
);

CREATE TABLE IF NOT EXISTS assessment_attempts (
    learner_id TEXT NOT NULL,
    attempt_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    course_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    state TEXT NOT NULL,
    attempt_json TEXT NOT NULL,
    PRIMARY KEY (learner_id, attempt_id),
    FOREIGN KEY (learner_id, version) REFERENCES curricula (learner_id, version),
    FOREIGN KEY (learner_id, session_id) REFERENCES study_sessions (learner_id, session_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS one_active_assessment
ON assessment_attempts (learner_id, version)
WHERE state IN ('preparing', 'open', 'grading');

CREATE TABLE IF NOT EXISTS assessment_issues (
    learner_id TEXT NOT NULL,
    report_id TEXT NOT NULL,
    attempt_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at REAL NOT NULL,
    PRIMARY KEY (learner_id, report_id),
    FOREIGN KEY (learner_id, attempt_id) REFERENCES assessment_attempts (learner_id, attempt_id)
);

CREATE TABLE IF NOT EXISTS course_completions (
    learner_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    course_id TEXT NOT NULL,
    PRIMARY KEY (learner_id, version, course_id),
    FOREIGN KEY (learner_id, version) REFERENCES curricula (learner_id, version)
);

CREATE TABLE IF NOT EXISTS curriculum_operations (
    learner_id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    action TEXT NOT NULL,
    input_fingerprint TEXT NOT NULL,
    worker_request_json TEXT NOT NULL,
    lease_token TEXT NOT NULL,
    lease_until REAL NOT NULL,
    result_json TEXT,
    PRIMARY KEY (learner_id, request_id)
);

INSERT INTO goal_previews (learner_id, preview_id, preview_json)
VALUES ('mech-interp-demo', '14dec768-d097-4149-90f0-b5c0493b1b4a', '{
  "goal": "I know introductory linear algebra, calculus, probability, and i want to become a mechanistic interpretability researcher. please help me",
  "interpreted_direction": "Build on your introductory linear algebra, calculus, and probability to become a mechanistic interpretability researcher. Start with neural networks and transformer internals, then learn to test causal explanations of model behavior. Finish with a bounded replication and extension of indirect object identification (IOI) in GPT-2 Small.",
  "milestones": [
    "Neural network foundations. Trace a forward pass, explain how backpropagation updates parameters, and connect logits and cross-entropy to next-token prediction.",
    "Transformer internals. Trace a prediction through token embeddings, attention heads, MLPs, the residual stream, and the unembedding. Identify where to inspect or intervene on activations.",
    "Controlled causal experiments. Use TransformerLens activation patching on matched clean and corrupted prompts. Compare an explanation’s predicted patching effect against the same intervention at a location the explanation does not implicate.",
    "Activation patching methods and metrics. Study Zhang and Nanda’s activation patching metrics and methods. Compare logit difference and probability as measures of recovery, and check how the corruption setup affects the result.",
    "Bounded IOI capstone. Read Wang et al.’s Interpretability in the Wild: a Circuit for Indirect Object Identification in GPT-2 Small. Replicate one reported circuit finding, then test whether it holds on one controlled variation of the IOI prompt template."
  ],
  "alternatives": []
}');

INSERT INTO curricula (learner_id, version, preview_id, proposal_json, active)
VALUES ('mech-interp-demo', 1, '14dec768-d097-4149-90f0-b5c0493b1b4a', '{
  "goal": "I know introductory linear algebra, calculus, probability, and i want to become a mechanistic interpretability researcher. please help me",
  "direction": "Build on your introductory linear algebra, calculus, and probability to become a mechanistic interpretability researcher. Start with neural networks and transformer internals, then learn to test causal explanations of model behavior. Finish with a bounded replication and extension of indirect object identification (IOI) in GPT-2 Small.",
  "milestones": [
    {
      "id": "milestone-network-foundations",
      "description": "Trace a forward pass, use backpropagation to compute a parameter update, and connect next-token logits, probabilities, and cross-entropy.",
      "course_ids": [
        "neural-network-foundations"
      ]
    },
    {
      "id": "milestone-transformer-internals",
      "description": "Trace a GPT-2 Small prediction through embeddings, attention heads, MLPs, the residual stream, and unembedding, and identify activation access points.",
      "course_ids": [
        "transformer-internals"
      ]
    },
    {
      "id": "milestone-controlled-patching",
      "description": "Use TransformerLens on matched clean and corrupted prompts to compare a predicted recovery effect at an implicated location with the same intervention at a comparison location.",
      "course_ids": [
        "controlled-activation-patching"
      ]
    },
    {
      "id": "milestone-patching-methods",
      "description": "Use Zhang and Nanda''s study to compare logit difference and probability as measures of recovery and test sensitivity to the corruption setup.",
      "course_ids": [
        "patching-methods-and-metrics"
      ]
    },
    {
      "id": "milestone-ioi-capstone",
      "description": "Read Wang et al., attempt a bounded replication of one reported GPT-2 Small IOI circuit finding, and test whether it holds under a controlled prompt-template variation.",
      "course_ids": [
        "gpt2-ioi-capstone"
      ]
    }
  ],
  "courses": [
    {
      "id": "neural-network-foundations",
      "title": "Neural Networks and Next-Token Prediction",
      "purpose": "Use introductory linear algebra, calculus, and probability to follow a neural network''s computations and explain how a prediction loss changes its weights.",
      "outcomes": [
        {
          "id": "outcome-network-computation",
          "statement": "Explain the forward and backward computations of a small multilayer perceptron."
        },
        {
          "id": "outcome-next-token-loss",
          "statement": "Translate vocabulary logits into probabilities and a next-token training loss."
        }
      ],
      "sources": [
        {
          "source_id": "web-e19ea7cbd1dc6d77827acf65",
          "title": "Backpropagation",
          "institution": "Dive into Deep Learning",
          "url": "https://d2l.ai/chapter_multilayer-perceptrons/backprop.html",
          "locator": "Public page excerpt"
        },
        {
          "source_id": "web-0396f439c9eca5a4c985fdfd",
          "title": "Language Models",
          "institution": "Dive into Deep Learning",
          "url": "https://d2l.ai/chapter_recurrent-neural-networks/language-model.html",
          "locator": "Public page excerpt"
        },
        {
          "source_id": "web-91fdaab4d6313db75fd12743",
          "title": "TransformerLens Main Demo",
          "institution": "TransformerLens Documentation",
          "url": "https://transformerlensorg.github.io/TransformerLens/generated/demos/Main_Demo.html",
          "locator": "Public page excerpt"
        }
      ],
      "topics": [
        {
          "id": "topic-mlp-forward",
          "title": "Affine layers, nonlinearities, and forward-pass shapes",
          "priority": "mandatory",
          "order": 1,
          "sources": [
            {
              "source_id": "web-e19ea7cbd1dc6d77827acf65",
              "title": "Backpropagation",
              "institution": "Dive into Deep Learning",
              "url": "https://d2l.ai/chapter_multilayer-perceptrons/backprop.html",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "topic-token-loss",
          "title": "Vocabulary logits, softmax, and next-token cross-entropy",
          "priority": "mandatory",
          "order": 2,
          "sources": [
            {
              "source_id": "web-0396f439c9eca5a4c985fdfd",
              "title": "Language Models",
              "institution": "Dive into Deep Learning",
              "url": "https://d2l.ai/chapter_recurrent-neural-networks/language-model.html",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-91fdaab4d6313db75fd12743",
              "title": "TransformerLens Main Demo",
              "institution": "TransformerLens Documentation",
              "url": "https://transformerlensorg.github.io/TransformerLens/generated/demos/Main_Demo.html",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "topic-mlp-backward",
          "title": "Reverse-mode differentiation and gradient updates",
          "priority": "mandatory",
          "order": 3,
          "sources": [
            {
              "source_id": "web-e19ea7cbd1dc6d77827acf65",
              "title": "Backpropagation",
              "institution": "Dive into Deep Learning",
              "url": "https://d2l.ai/chapter_multilayer-perceptrons/backprop.html",
              "locator": "Public page excerpt"
            }
          ]
        }
      ],
      "objectives": [
        {
          "id": "trace-mlp-computations",
          "course_id": "neural-network-foundations",
          "topic_ids": [
            "topic-mlp-forward"
          ],
          "outcome_ids": [
            "outcome-network-computation"
          ],
          "statement": "Trace a numerical input through a small MLP and account for each intermediate shape.",
          "depth": "apply",
          "priority": "mandatory",
          "demonstration": {
            "task_form": "Annotate a two-layer computational graph with matrix dimensions and calculate its intermediate activations and output logits.",
            "reasoning_required": true
          },
          "sources": [
            {
              "source_id": "web-e19ea7cbd1dc6d77827acf65",
              "title": "Backpropagation",
              "institution": "Dive into Deep Learning",
              "url": "https://d2l.ai/chapter_multilayer-perceptrons/backprop.html",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "score-next-token-prediction",
          "course_id": "neural-network-foundations",
          "topic_ids": [
            "topic-token-loss"
          ],
          "outcome_ids": [
            "outcome-next-token-loss"
          ],
          "statement": "Explain how logits at a sequence position determine the loss for the observed next token.",
          "depth": "explain",
          "priority": "mandatory",
          "demonstration": {
            "task_form": "Given logits at two positions in a toy sequence, align each vector with its next-token target, compute softmax and mean negative log probability, and explain how increasing a target logit affects the loss.",
            "reasoning_required": true
          },
          "sources": [
            {
              "source_id": "web-0396f439c9eca5a4c985fdfd",
              "title": "Language Models",
              "institution": "Dive into Deep Learning",
              "url": "https://d2l.ai/chapter_recurrent-neural-networks/language-model.html",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-91fdaab4d6313db75fd12743",
              "title": "TransformerLens Main Demo",
              "institution": "TransformerLens Documentation",
              "url": "https://transformerlensorg.github.io/TransformerLens/generated/demos/Main_Demo.html",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "derive-gradient-update",
          "course_id": "neural-network-foundations",
          "topic_ids": [
            "topic-mlp-backward"
          ],
          "outcome_ids": [
            "outcome-network-computation"
          ],
          "statement": "Use the chain rule to compute gradients and distinguish the backward pass from the subsequent parameter update.",
          "depth": "apply",
          "priority": "mandatory",
          "demonstration": {
            "task_form": "Starting with a supplied loss gradient at the output of the toy MLP, propagate it through the weight, bias, and nonlinearity operations. Compute one gradient-descent weight update and explain where a cached forward activation enters the calculation.",
            "reasoning_required": true
          },
          "sources": [
            {
              "source_id": "web-e19ea7cbd1dc6d77827acf65",
              "title": "Backpropagation",
              "institution": "Dive into Deep Learning",
              "url": "https://d2l.ai/chapter_multilayer-perceptrons/backprop.html",
              "locator": "Public page excerpt"
            }
          ]
        }
      ]
    },
    {
      "id": "transformer-internals",
      "title": "GPT-2 Small Internals",
      "purpose": "Follow a next-token prediction through GPT-2 Small and map the computation to the activation tensors exposed by TransformerLens.",
      "outcomes": [
        {
          "id": "outcome-transformer-trace",
          "statement": "Explain how GPT-2 Small turns a token sequence into next-token logits."
        },
        {
          "id": "outcome-transformer-access",
          "statement": "Locate activation tensors and identify the axes needed to inspect or intervene at a chosen site."
        }
      ],
      "sources": [
        {
          "source_id": "web-b948d6282416b58671396883",
          "title": "A Mathematical Framework for Transformer Circuits",
          "institution": "Transformer Circuits",
          "url": "https://transformer-circuits.pub/2021/framework/index.html",
          "locator": "Public page excerpt"
        },
        {
          "source_id": "web-91fdaab4d6313db75fd12743",
          "title": "TransformerLens Main Demo",
          "institution": "TransformerLens Documentation",
          "url": "https://transformerlensorg.github.io/TransformerLens/generated/demos/Main_Demo.html",
          "locator": "Public page excerpt"
        },
        {
          "source_id": "web-1bf1806b99246f5df378bf11",
          "title": "The Hook System",
          "institution": "TransformerLens Documentation",
          "url": "https://transformerlensorg.github.io/TransformerLens/content/hook_system.html",
          "locator": "Public page excerpt"
        }
      ],
      "topics": [
        {
          "id": "topic-residual-blocks",
          "title": "Embeddings, residual updates, MLPs, layer normalization, and unembedding",
          "priority": "mandatory",
          "order": 1,
          "sources": [
            {
              "source_id": "web-b948d6282416b58671396883",
              "title": "A Mathematical Framework for Transformer Circuits",
              "institution": "Transformer Circuits",
              "url": "https://transformer-circuits.pub/2021/framework/index.html",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-91fdaab4d6313db75fd12743",
              "title": "TransformerLens Main Demo",
              "institution": "TransformerLens Documentation",
              "url": "https://transformerlensorg.github.io/TransformerLens/generated/demos/Main_Demo.html",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "topic-causal-attention",
          "title": "Causal attention, query-key patterns, and output-value contributions",
          "priority": "mandatory",
          "order": 2,
          "sources": [
            {
              "source_id": "web-b948d6282416b58671396883",
              "title": "A Mathematical Framework for Transformer Circuits",
              "institution": "Transformer Circuits",
              "url": "https://transformer-circuits.pub/2021/framework/index.html",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-91fdaab4d6313db75fd12743",
              "title": "TransformerLens Main Demo",
              "institution": "TransformerLens Documentation",
              "url": "https://transformerlensorg.github.io/TransformerLens/generated/demos/Main_Demo.html",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "topic-activation-access",
          "title": "TransformerLens activation cache, hook locations, and tensor axes",
          "priority": "mandatory",
          "order": 3,
          "sources": [
            {
              "source_id": "web-91fdaab4d6313db75fd12743",
              "title": "TransformerLens Main Demo",
              "institution": "TransformerLens Documentation",
              "url": "https://transformerlensorg.github.io/TransformerLens/generated/demos/Main_Demo.html",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-1bf1806b99246f5df378bf11",
              "title": "The Hook System",
              "institution": "TransformerLens Documentation",
              "url": "https://transformerlensorg.github.io/TransformerLens/content/hook_system.html",
              "locator": "Public page excerpt"
            }
          ]
        }
      ],
      "objectives": [
        {
          "id": "trace-transformer-prediction",
          "course_id": "transformer-internals",
          "topic_ids": [
            "topic-residual-blocks"
          ],
          "outcome_ids": [
            "outcome-transformer-trace"
          ],
          "statement": "Explain how embedding, block computations, and unembedding produce logits at a selected position.",
          "depth": "explain",
          "priority": "mandatory",
          "demonstration": {
            "task_form": "Draw the computation from the token embedding to logits for a short prompt. Mark where attention and MLPs read and update the residual stream, where normalization occurs, and which position predicts the next token.",
            "reasoning_required": true
          },
          "sources": [
            {
              "source_id": "web-b948d6282416b58671396883",
              "title": "A Mathematical Framework for Transformer Circuits",
              "institution": "Transformer Circuits",
              "url": "https://transformer-circuits.pub/2021/framework/index.html",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-91fdaab4d6313db75fd12743",
              "title": "TransformerLens Main Demo",
              "institution": "TransformerLens Documentation",
              "url": "https://transformerlensorg.github.io/TransformerLens/generated/demos/Main_Demo.html",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "interpret-head-pattern-and-output",
          "course_id": "transformer-internals",
          "topic_ids": [
            "topic-causal-attention"
          ],
          "outcome_ids": [
            "outcome-transformer-trace"
          ],
          "statement": "Distinguish where a head attends from what it writes to the residual stream.",
          "depth": "analyze",
          "priority": "mandatory",
          "demonstration": {
            "task_form": "Annotate one cached attention row with its destination and allowed source tokens. Explain how query-key scores determine the pattern and how the attended value vectors and output projection determine the head''s contribution.",
            "reasoning_required": true
          },
          "sources": [
            {
              "source_id": "web-b948d6282416b58671396883",
              "title": "A Mathematical Framework for Transformer Circuits",
              "institution": "Transformer Circuits",
              "url": "https://transformer-circuits.pub/2021/framework/index.html",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-91fdaab4d6313db75fd12743",
              "title": "TransformerLens Main Demo",
              "institution": "TransformerLens Documentation",
              "url": "https://transformerlensorg.github.io/TransformerLens/generated/demos/Main_Demo.html",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "map-transformer-hooks",
          "course_id": "transformer-internals",
          "topic_ids": [
            "topic-activation-access"
          ],
          "outcome_ids": [
            "outcome-transformer-access"
          ],
          "statement": "Map candidate intervention sites to TransformerLens hooks and the indices needed to access them.",
          "depth": "apply",
          "priority": "mandatory",
          "demonstration": {
            "task_form": "Run a short prompt with the activation cache. Record the hook names and observed shapes for a head activation, a post-block residual activation, and an MLP activation. Show which slice would be edited to target one token and, where applicable, one head.",
            "reasoning_required": true
          },
          "sources": [
            {
              "source_id": "web-91fdaab4d6313db75fd12743",
              "title": "TransformerLens Main Demo",
              "institution": "TransformerLens Documentation",
              "url": "https://transformerlensorg.github.io/TransformerLens/generated/demos/Main_Demo.html",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-1bf1806b99246f5df378bf11",
              "title": "The Hook System",
              "institution": "TransformerLens Documentation",
              "url": "https://transformerlensorg.github.io/TransformerLens/content/hook_system.html",
              "locator": "Public page excerpt"
            }
          ]
        }
      ]
    },
    {
      "id": "controlled-activation-patching",
      "title": "Controlled Causal Experiments with TransformerLens",
      "purpose": "Test a prediction about where clean activations restore a behavior on a matched corrupted prompt.",
      "outcomes": [
        {
          "id": "outcome-patching-execution",
          "statement": "Run reproducible clean-to-corrupted activation patches with matched inputs and baseline measurements."
        },
        {
          "id": "outcome-patching-interpretation",
          "statement": "Assess a causal prediction against an intervention at a comparison location."
        }
      ],
      "sources": [
        {
          "source_id": "web-1bf1806b99246f5df378bf11",
          "title": "The Hook System",
          "institution": "TransformerLens Documentation",
          "url": "https://transformerlensorg.github.io/TransformerLens/content/hook_system.html",
          "locator": "Public page excerpt"
        },
        {
          "source_id": "web-42930310e5028176c22b4ad4",
          "title": "How to Use and Interpret Activation Patching",
          "institution": "Heimersheim and Nanda",
          "url": "https://arxiv.org/html/2404.15255",
          "locator": "Public page excerpt"
        },
        {
          "source_id": "web-798b266831c5381057818361",
          "title": "Towards Best Practices of Activation Patching in Language Models",
          "institution": "Zhang and Nanda",
          "url": "https://arxiv.org/html/2309.16042",
          "locator": "Public page excerpt"
        }
      ],
      "topics": [
        {
          "id": "topic-matched-baselines",
          "title": "Matched prompts, token alignment, and clean and corrupted baselines",
          "priority": "mandatory",
          "order": 1,
          "sources": [
            {
              "source_id": "web-42930310e5028176c22b4ad4",
              "title": "How to Use and Interpret Activation Patching",
              "institution": "Heimersheim and Nanda",
              "url": "https://arxiv.org/html/2404.15255",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-798b266831c5381057818361",
              "title": "Towards Best Practices of Activation Patching in Language Models",
              "institution": "Zhang and Nanda",
              "url": "https://arxiv.org/html/2309.16042",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "topic-hook-replacement",
          "title": "Cached clean activations and hook-based replacement",
          "priority": "mandatory",
          "order": 2,
          "sources": [
            {
              "source_id": "web-1bf1806b99246f5df378bf11",
              "title": "The Hook System",
              "institution": "TransformerLens Documentation",
              "url": "https://transformerlensorg.github.io/TransformerLens/content/hook_system.html",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-42930310e5028176c22b4ad4",
              "title": "How to Use and Interpret Activation Patching",
              "institution": "Heimersheim and Nanda",
              "url": "https://arxiv.org/html/2404.15255",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "topic-site-control",
          "title": "Predicted recovery and comparison-site interventions",
          "priority": "mandatory",
          "order": 3,
          "sources": [
            {
              "source_id": "web-42930310e5028176c22b4ad4",
              "title": "How to Use and Interpret Activation Patching",
              "institution": "Heimersheim and Nanda",
              "url": "https://arxiv.org/html/2404.15255",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-798b266831c5381057818361",
              "title": "Towards Best Practices of Activation Patching in Language Models",
              "institution": "Zhang and Nanda",
              "url": "https://arxiv.org/html/2309.16042",
              "locator": "Public page excerpt"
            }
          ]
        }
      ],
      "objectives": [
        {
          "id": "design-clean-corrupt-baselines",
          "course_id": "controlled-activation-patching",
          "topic_ids": [
            "topic-matched-baselines"
          ],
          "outcome_ids": [
            "outcome-patching-execution"
          ],
          "statement": "Construct matched prompts with a measurable difference in a fixed next-token preference.",
          "depth": "apply",
          "priority": "mandatory",
          "demonstration": {
            "task_form": "Construct paired prompts differing in a targeted token substitution. Verify alignment at the candidate patch positions and verify that both answer candidates are single tokens. Report the unpatched clean and corrupted target-minus-contrast logit differences.",
            "reasoning_required": true
          },
          "sources": [
            {
              "source_id": "web-42930310e5028176c22b4ad4",
              "title": "How to Use and Interpret Activation Patching",
              "institution": "Heimersheim and Nanda",
              "url": "https://arxiv.org/html/2404.15255",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-798b266831c5381057818361",
              "title": "Towards Best Practices of Activation Patching in Language Models",
              "institution": "Zhang and Nanda",
              "url": "https://arxiv.org/html/2309.16042",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "run-matched-clean-to-corrupt-patches",
          "course_id": "controlled-activation-patching",
          "topic_ids": [
            "topic-hook-replacement"
          ],
          "outcome_ids": [
            "outcome-patching-execution"
          ],
          "statement": "Use TransformerLens to replace a specified corrupted activation slice with its clean counterpart.",
          "depth": "apply",
          "priority": "mandatory",
          "demonstration": {
            "task_form": "Provide a notebook that caches the clean run, patches a selected slice during the corrupted forward pass, and records the change from the unpatched corrupted baseline. Check the implementation by replacing the destination slice with its own cached value and confirming the output matches within numerical tolerance.",
            "reasoning_required": true
          },
          "sources": [
            {
              "source_id": "web-1bf1806b99246f5df378bf11",
              "title": "The Hook System",
              "institution": "TransformerLens Documentation",
              "url": "https://transformerlensorg.github.io/TransformerLens/content/hook_system.html",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-42930310e5028176c22b4ad4",
              "title": "How to Use and Interpret Activation Patching",
              "institution": "Heimersheim and Nanda",
              "url": "https://arxiv.org/html/2404.15255",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "assess-implicated-versus-comparison-site",
          "course_id": "controlled-activation-patching",
          "topic_ids": [
            "topic-site-control"
          ],
          "outcome_ids": [
            "outcome-patching-interpretation"
          ],
          "statement": "Evaluate whether the intervention effect is larger where a proposed explanation predicts recovery.",
          "depth": "analyze",
          "priority": "mandatory",
          "demonstration": {
            "task_form": "Before patching, state the predicted effect at an implicated site and pick a same-type comparison site outside the proposed explanation. Apply the same replacement protocol to each site on the same pairs. Report the paired effects and explain whether they support the location-specific prediction.",
            "reasoning_required": true
          },
          "sources": [
            {
              "source_id": "web-42930310e5028176c22b4ad4",
              "title": "How to Use and Interpret Activation Patching",
              "institution": "Heimersheim and Nanda",
              "url": "https://arxiv.org/html/2404.15255",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-798b266831c5381057818361",
              "title": "Towards Best Practices of Activation Patching in Language Models",
              "institution": "Zhang and Nanda",
              "url": "https://arxiv.org/html/2309.16042",
              "locator": "Public page excerpt"
            }
          ]
        }
      ]
    },
    {
      "id": "patching-methods-and-metrics",
      "title": "Activation Patching Metrics and Corruptions",
      "purpose": "Use Zhang and Nanda''s study to examine how measurement and corruption choices affect the interpretation of patching results.",
      "outcomes": [
        {
          "id": "outcome-metric-comparison",
          "statement": "Explain when recovery measured by logit difference and by target probability yields different conclusions."
        },
        {
          "id": "outcome-corruption-comparison",
          "statement": "Assess whether a localization result is sensitive to the corruption method."
        }
      ],
      "sources": [
        {
          "source_id": "web-798b266831c5381057818361",
          "title": "Towards Best Practices of Activation Patching in Language Models",
          "institution": "Zhang and Nanda",
          "url": "https://arxiv.org/html/2309.16042",
          "locator": "Public page excerpt"
        },
        {
          "source_id": "web-42930310e5028176c22b4ad4",
          "title": "How to Use and Interpret Activation Patching",
          "institution": "Heimersheim and Nanda",
          "url": "https://arxiv.org/html/2404.15255",
          "locator": "Public page excerpt"
        }
      ],
      "topics": [
        {
          "id": "topic-recovery-metrics",
          "title": "Logit difference and target-token probability",
          "priority": "mandatory",
          "order": 1,
          "sources": [
            {
              "source_id": "web-798b266831c5381057818361",
              "title": "Towards Best Practices of Activation Patching in Language Models",
              "institution": "Zhang and Nanda",
              "url": "https://arxiv.org/html/2309.16042",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "topic-corruption-methods",
          "title": "Symmetric token replacement and Gaussian noise corruption",
          "priority": "mandatory",
          "order": 2,
          "sources": [
            {
              "source_id": "web-798b266831c5381057818361",
              "title": "Towards Best Practices of Activation Patching in Language Models",
              "institution": "Zhang and Nanda",
              "url": "https://arxiv.org/html/2309.16042",
              "locator": "Public page excerpt"
            }
          ]
        }
      ],
      "objectives": [
        {
          "id": "compare-recovery-metrics",
          "course_id": "patching-methods-and-metrics",
          "topic_ids": [
            "topic-recovery-metrics"
          ],
          "outcome_ids": [
            "outcome-metric-comparison"
          ],
          "statement": "Compare the two recovery metrics on the same baseline and patched outputs.",
          "depth": "analyze",
          "priority": "mandatory",
          "demonstration": {
            "task_form": "Read Zhang and Nanda''s metric comparison. Reuse the previous experiment''s output logits and tabulate the signed change from the corrupted baseline for both target-minus-contrast logit difference and target probability. Compare site rankings and explain how changes in other vocabulary logits could affect one measure.",
            "reasoning_required": true
          },
          "sources": [
            {
              "source_id": "web-798b266831c5381057818361",
              "title": "Towards Best Practices of Activation Patching in Language Models",
              "institution": "Zhang and Nanda",
              "url": "https://arxiv.org/html/2309.16042",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "assess-corruption-sensitivity",
          "course_id": "patching-methods-and-metrics",
          "topic_ids": [
            "topic-corruption-methods",
            "topic-recovery-metrics"
          ],
          "outcome_ids": [
            "outcome-corruption-comparison"
          ],
          "statement": "Test whether recovery at the same sites changes across two corruption methods.",
          "depth": "analyze",
          "priority": "mandatory",
          "demonstration": {
            "task_form": "Use Zhang and Nanda''s symmetric token replacement and Gaussian noise procedures on a small common set of clean examples. Hold the model, patch locations, clean activation source, and primary metric fixed. Record the noise settings and seed, each corruption''s baseline effect, and the recovery at each site. Explain how differences in the corrupted baselines affect what can be inferred about localization.",
            "reasoning_required": true
          },
          "sources": [
            {
              "source_id": "web-798b266831c5381057818361",
              "title": "Towards Best Practices of Activation Patching in Language Models",
              "institution": "Zhang and Nanda",
              "url": "https://arxiv.org/html/2309.16042",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-42930310e5028176c22b4ad4",
              "title": "How to Use and Interpret Activation Patching",
              "institution": "Heimersheim and Nanda",
              "url": "https://arxiv.org/html/2404.15255",
              "locator": "Public page excerpt"
            }
          ]
        }
      ]
    },
    {
      "id": "gpt2-ioi-capstone",
      "title": "GPT-2 Small IOI Circuit Replication",
      "purpose": "Reproduce a specific path-patching comparison from Wang et al. and test it on a single controlled change to the IOI template.",
      "outcomes": [
        {
          "id": "outcome-ioi-replication",
          "statement": "Document whether the reported effect of S-Inhibition Heads on Name Mover queries appears in a bounded GPT-2 Small replication."
        },
        {
          "id": "outcome-ioi-extension",
          "statement": "Evaluate whether the same reported effect persists under one controlled IOI prompt-template variation."
        }
      ],
      "sources": [
        {
          "source_id": "web-4438e994553272c5ec23aad6",
          "title": "Interpretability in the Wild: Indirect Object Identification in GPT-2 Small",
          "institution": "Wang et al.",
          "url": "https://arxiv.org/html/2211.00593",
          "locator": "Public page excerpt"
        },
        {
          "source_id": "web-1bf1806b99246f5df378bf11",
          "title": "The Hook System",
          "institution": "TransformerLens Documentation",
          "url": "https://transformerlensorg.github.io/TransformerLens/content/hook_system.html",
          "locator": "Public page excerpt"
        },
        {
          "source_id": "web-798b266831c5381057818361",
          "title": "Towards Best Practices of Activation Patching in Language Models",
          "institution": "Zhang and Nanda",
          "url": "https://arxiv.org/html/2309.16042",
          "locator": "Public page excerpt"
        }
      ],
      "topics": [
        {
          "id": "topic-ioi-baselines",
          "title": "IOI and ABC prompt distributions and answer logit difference",
          "priority": "mandatory",
          "order": 1,
          "sources": [
            {
              "source_id": "web-4438e994553272c5ec23aad6",
              "title": "Interpretability in the Wild: Indirect Object Identification in GPT-2 Small",
              "institution": "Wang et al.",
              "url": "https://arxiv.org/html/2211.00593",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "topic-ioi-path-patching",
          "title": "Path patching from S-Inhibition Heads to Name Mover queries",
          "priority": "mandatory",
          "order": 2,
          "sources": [
            {
              "source_id": "web-4438e994553272c5ec23aad6",
              "title": "Interpretability in the Wild: Indirect Object Identification in GPT-2 Small",
              "institution": "Wang et al.",
              "url": "https://arxiv.org/html/2211.00593",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-1bf1806b99246f5df378bf11",
              "title": "The Hook System",
              "institution": "TransformerLens Documentation",
              "url": "https://transformerlensorg.github.io/TransformerLens/content/hook_system.html",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "topic-ioi-template-variation",
          "title": "Paired IOI prompt-template variation under a fixed intervention",
          "priority": "mandatory",
          "order": 3,
          "sources": [
            {
              "source_id": "web-4438e994553272c5ec23aad6",
              "title": "Interpretability in the Wild: Indirect Object Identification in GPT-2 Small",
              "institution": "Wang et al.",
              "url": "https://arxiv.org/html/2211.00593",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-798b266831c5381057818361",
              "title": "Towards Best Practices of Activation Patching in Language Models",
              "institution": "Zhang and Nanda",
              "url": "https://arxiv.org/html/2309.16042",
              "locator": "Public page excerpt"
            }
          ]
        }
      ],
      "objectives": [
        {
          "id": "prepare-ioi-abc-pairs",
          "course_id": "gpt2-ioi-capstone",
          "topic_ids": [
            "topic-ioi-baselines"
          ],
          "outcome_ids": [
            "outcome-ioi-replication"
          ],
          "statement": "Prepare aligned IOI and ABC examples and establish the clean IOI behavior to be explained.",
          "depth": "apply",
          "priority": "mandatory",
          "demonstration": {
            "task_form": "Read Wang et al.''s IOI setup and Figure 4. Build a fixed small batch using one paper template and its corresponding ABC replacements. Annotate the subject, indirect object, and prediction positions, verify token alignment and single-token candidate names, and report unpatched indirect-object-minus-subject logit differences for the IOI examples.",
            "reasoning_required": true
          },
          "sources": [
            {
              "source_id": "web-4438e994553272c5ec23aad6",
              "title": "Interpretability in the Wild: Indirect Object Identification in GPT-2 Small",
              "institution": "Wang et al.",
              "url": "https://arxiv.org/html/2211.00593",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "replicate-s-inhibition-query-path",
          "course_id": "gpt2-ioi-capstone",
          "topic_ids": [
            "topic-ioi-path-patching"
          ],
          "outcome_ids": [
            "outcome-ioi-replication"
          ],
          "statement": "Test the reported decrease in IOI logit difference when ABC activations are patched along S-Inhibition-to-Name-Mover-query paths.",
          "depth": "analyze",
          "priority": "mandatory",
          "demonstration": {
            "task_form": "Follow the paper''s Figure 4 path-patching procedure. Use the ABC run as the activation source and the IOI run as the base. For sender heads 7.3, 7.9, 8.6, and 8.10 individually, intervene through the Name Mover query inputs using the paper''s recomputation procedure. Include a prespecified same-layer comparison sender and unpatched IOI baselines. Report per-example and mean changes in indirect-object-minus-subject logit difference and identify which effects agree with the reported direction.",
            "reasoning_required": true
          },
          "sources": [
            {
              "source_id": "web-4438e994553272c5ec23aad6",
              "title": "Interpretability in the Wild: Indirect Object Identification in GPT-2 Small",
              "institution": "Wang et al.",
              "url": "https://arxiv.org/html/2211.00593",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-1bf1806b99246f5df378bf11",
              "title": "The Hook System",
              "institution": "TransformerLens Documentation",
              "url": "https://transformerlensorg.github.io/TransformerLens/content/hook_system.html",
              "locator": "Public page excerpt"
            }
          ]
        },
        {
          "id": "test-controlled-ioi-template-variation",
          "course_id": "gpt2-ioi-capstone",
          "topic_ids": [
            "topic-ioi-baselines",
            "topic-ioi-path-patching",
            "topic-ioi-template-variation"
          ],
          "outcome_ids": [
            "outcome-ioi-extension"
          ],
          "statement": "Determine whether the same head-to-query effect persists when one contextual word in the template changes.",
          "depth": "analyze",
          "priority": "mandatory",
          "demonstration": {
            "task_form": "Propose replacing one contextual noun with another of the same token length, such as the place named in the opening clause. Verify actual token positions, apply the edit to both IOI and ABC versions, and keep the names, candidate tokens, model, intervention paths, comparison sender, and metric fixed. Report clean baselines for both templates and paired changes in patch effects. State whether the observed direction and magnitude persist on this batch and whether weaker baseline IOI behavior limits the comparison.",
            "reasoning_required": true
          },
          "sources": [
            {
              "source_id": "web-4438e994553272c5ec23aad6",
              "title": "Interpretability in the Wild: Indirect Object Identification in GPT-2 Small",
              "institution": "Wang et al.",
              "url": "https://arxiv.org/html/2211.00593",
              "locator": "Public page excerpt"
            },
            {
              "source_id": "web-798b266831c5381057818361",
              "title": "Towards Best Practices of Activation Patching in Language Models",
              "institution": "Zhang and Nanda",
              "url": "https://arxiv.org/html/2309.16042",
              "locator": "Public page excerpt"
            }
          ]
        }
      ]
    }
  ],
  "prerequisites": [
    {
      "upstream_course_id": "neural-network-foundations",
      "downstream_course_id": "transformer-internals",
      "upstream_objective_ids": [
        "trace-mlp-computations",
        "score-next-token-prediction"
      ],
      "reason": "The transformer trace uses matrix shapes to follow block computations and next-token indexing to identify the output to explain.",
      "sources": [
        {
          "source_id": "web-b948d6282416b58671396883",
          "title": "A Mathematical Framework for Transformer Circuits",
          "institution": "Transformer Circuits",
          "url": "https://transformer-circuits.pub/2021/framework/index.html",
          "locator": "Public page excerpt"
        },
        {
          "source_id": "web-91fdaab4d6313db75fd12743",
          "title": "TransformerLens Main Demo",
          "institution": "TransformerLens Documentation",
          "url": "https://transformerlensorg.github.io/TransformerLens/generated/demos/Main_Demo.html",
          "locator": "Public page excerpt"
        }
      ],
      "academic_inference": true
    },
    {
      "upstream_course_id": "transformer-internals",
      "downstream_course_id": "controlled-activation-patching",
      "upstream_objective_ids": [
        "map-transformer-hooks"
      ],
      "reason": "Patching uses the hook and tensor axes to replace the intended activation slice while preserving other positions and heads.",
      "sources": [
        {
          "source_id": "web-1bf1806b99246f5df378bf11",
          "title": "The Hook System",
          "institution": "TransformerLens Documentation",
          "url": "https://transformerlensorg.github.io/TransformerLens/content/hook_system.html",
          "locator": "Public page excerpt"
        }
      ],
      "academic_inference": true
    },
    {
      "upstream_course_id": "controlled-activation-patching",
      "downstream_course_id": "patching-methods-and-metrics",
      "upstream_objective_ids": [
        "run-matched-clean-to-corrupt-patches",
        "assess-implicated-versus-comparison-site"
      ],
      "reason": "The methods comparison reuses a matched intervention and its baseline runs so metric and corruption choices can be varied separately.",
      "sources": [
        {
          "source_id": "web-798b266831c5381057818361",
          "title": "Towards Best Practices of Activation Patching in Language Models",
          "institution": "Zhang and Nanda",
          "url": "https://arxiv.org/html/2309.16042",
          "locator": "Public page excerpt"
        },
        {
          "source_id": "web-42930310e5028176c22b4ad4",
          "title": "How to Use and Interpret Activation Patching",
          "institution": "Heimersheim and Nanda",
          "url": "https://arxiv.org/html/2404.15255",
          "locator": "Public page excerpt"
        }
      ],
      "academic_inference": true
    },
    {
      "upstream_course_id": "patching-methods-and-metrics",
      "downstream_course_id": "gpt2-ioi-capstone",
      "upstream_objective_ids": [
        "compare-recovery-metrics",
        "assess-corruption-sensitivity"
      ],
      "reason": "The capstone uses a fixed logit-difference definition and a consistent replacement procedure across prompt conditions to make the two path-patching results comparable.",
      "sources": [
        {
          "source_id": "web-4438e994553272c5ec23aad6",
          "title": "Interpretability in the Wild: Indirect Object Identification in GPT-2 Small",
          "institution": "Wang et al.",
          "url": "https://arxiv.org/html/2211.00593",
          "locator": "Public page excerpt"
        },
        {
          "source_id": "web-798b266831c5381057818361",
          "title": "Towards Best Practices of Activation Patching in Language Models",
          "institution": "Zhang and Nanda",
          "url": "https://arxiv.org/html/2309.16042",
          "locator": "Public page excerpt"
        }
      ],
      "academic_inference": true
    },
    {
      "upstream_course_id": "controlled-activation-patching",
      "downstream_course_id": "gpt2-ioi-capstone",
      "upstream_objective_ids": [
        "run-matched-clean-to-corrupt-patches",
        "assess-implicated-versus-comparison-site"
      ],
      "reason": "The capstone applies activation replacement and comparison-site reasoning to a specified sender-to-receiver path. The Wang et al. reading supplies the path-specific procedure.",
      "sources": [
        {
          "source_id": "web-4438e994553272c5ec23aad6",
          "title": "Interpretability in the Wild: Indirect Object Identification in GPT-2 Small",
          "institution": "Wang et al.",
          "url": "https://arxiv.org/html/2211.00593",
          "locator": "Public page excerpt"
        },
        {
          "source_id": "web-1bf1806b99246f5df378bf11",
          "title": "The Hook System",
          "institution": "TransformerLens Documentation",
          "url": "https://transformerlensorg.github.io/TransformerLens/content/hook_system.html",
          "locator": "Public page excerpt"
        }
      ],
      "academic_inference": true
    }
  ]
}', 1);

INSERT INTO study_sessions (learner_id, session_id, version, course_id, session_json)
VALUES ('mech-interp-demo', 'b0ec49c1-b8f1-4c2b-8045-adbf7f2b9142', 1, 'neural-network-foundations', '{
  "context": {
    "session_id": "b0ec49c1-b8f1-4c2b-8045-adbf7f2b9142",
    "curriculum_version": 1,
    "course_id": "neural-network-foundations",
    "preferences": {
      "language": null,
      "accessibility": [],
      "explanation": []
    },
    "evidence": [
      {
        "id": "94121746-0966-4cf0-b6e8-b34af9b26223:0",
        "kind": "tutor_observation",
        "origin_id": "94121746-0966-4cf0-b6e8-b34af9b26223",
        "curriculum_version": 1,
        "course_id": "neural-network-foundations",
        "objective_id": "trace-mlp-computations",
        "status": "difficulty",
        "basis": "im missing the background",
        "assistance": null,
        "exercise_id": null,
        "corrects_ids": []
      },
      {
        "id": "4ba9f262-b966-444f-83a2-3ce5191d2688:0",
        "kind": "tutor_observation",
        "origin_id": "4ba9f262-b966-444f-83a2-3ce5191d2688",
        "curriculum_version": 1,
        "course_id": "neural-network-foundations",
        "objective_id": "trace-mlp-computations",
        "status": "learner_preference",
        "basis": "i need a more graphical understanding of what''s happening",
        "assistance": null,
        "exercise_id": null,
        "corrects_ids": []
      },
      {
        "id": "4ba9f262-b966-444f-83a2-3ce5191d2688:1",
        "kind": "tutor_observation",
        "origin_id": "4ba9f262-b966-444f-83a2-3ce5191d2688",
        "curriculum_version": 1,
        "course_id": "neural-network-foundations",
        "objective_id": "trace-mlp-computations",
        "status": "difficulty",
        "basis": "the way you''re explaining doesn''t make sense at all",
        "assistance": null,
        "exercise_id": null,
        "corrects_ids": []
      }
    ],
    "transcript": [
      {
        "turn_id": "eae402fb-3749-4d49-8657-49c781442f8b",
        "objective_id": "trace-mlp-computations",
        "learner_input": "",
        "reply": "## Trace a two-layer MLP\n\nA forward pass computes the output from the input, one operation at a time. The three operations we’ll track are matrix multiplication, broadcasted bias addition, and elementwise activation. Keeping track of shapes tells you whether each operation fits and what each output entry represents.\n\nWe’ll use rows for examples and columns for features or units. For a product shaped (m × n)(n × p), the inner dimensions must match. Each output entry is a dot product of length n, and the outer dimensions give the result shape m × p. A bias row has one entry per output column and is added to every example row. An elementwise activation changes entries individually, so it preserves shape.\n\n## Worked example\n\nTake one input with three features, a hidden layer with two units, and an output layer with three logits. A logit here is a raw output score.\n\n**1. Multiply by the first weight matrix.** Let X = [[2, −1, 1]] have shape 1 × 3, and let W₁ = [[1, 0], [2, 1], [0, −1]] have shape 3 × 2. The first output entry uses the first column of W₁, giving 2·1 + (−1)·2 + 1·0 = 0. The second uses the second column, giving 2·0 + (−1)·1 + 1·(−1) = −2. The product XW₁ = [[0, −2]] has shape 1 × 2.\n\n**2. Add the hidden bias and apply ReLU.** The bias row b₁ = [[1, 0]] has shape 1 × 2. Adding it gives the pre-activation Z₁ = [[1, −2]], still 1 × 2. ReLU applies max(0, z) to each entry, so the hidden activation H = [[1, 0]] also has shape 1 × 2. The negative entry becomes zero, and its column still occupies a place in H.\n\n**3. Multiply by the second weight matrix and add the output bias.** Let W₂ = [[2, −1, 3], [1, 2, 0]] have shape 2 × 3. The inner dimension is 2 because the layer receives the two hidden activations. Since H = [[1, 0]], each dot product takes one times the corresponding first-row weight plus zero times the second-row weight. This gives HW₂ = [[2, −1, 3]], a 1 × 3 row. Add the 1 × 3 bias b₂ = [[0, 1, −1]] to obtain the logits [[2, 0, 2]], also 1 × 3. This example ends at the bias addition.\n\n## Annotate the graph\n\nRead the graph left to right as X → XW₁ → Z₁ → H → HW₂ → logits. The shapes along that path are 1 × 3 → 1 × 2 → 1 × 2 → 1 × 2 → 1 × 3 → 1 × 3. To account for each node, label its operation, shape, and numerical value. Label the weight and bias inputs where they enter the graph, too. The multiplications set the number of columns at each layer. Bias addition and ReLU preserve the shape of the array they act on.",
        "source_references": [
          {
            "source_id": "web-e19ea7cbd1dc6d77827acf65",
            "title": "Backpropagation",
            "institution": "Dive into Deep Learning",
            "url": "https://d2l.ai/chapter_multilayer-perceptrons/backprop.html",
            "locator": "Public page excerpt"
          }
        ],
        "source_use": {
          "web-e19ea7cbd1dc6d77827acf65": "public page excerpt"
        },
        "handoff": {
          "assignment_revision": 1,
          "strategy_id": "guided_practice",
          "strategy_version": 2,
          "supplied_source_count": 1,
          "prior_evidence_count": 0,
          "observation_count": 0,
          "advisory_action": "continue",
          "evidence_types": [],
          "next_strategy_id": null,
          "strategy_change_signal": null,
          "strategy_change_evidence_count": 0
        }
      },
      {
        "turn_id": "94121746-0966-4cf0-b6e8-b34af9b26223",
        "objective_id": "trace-mlp-computations",
        "learner_input": "im missing the background, what is this about",
        "reply": "## What is this about?\n\nAn MLP, short for **multilayer perceptron**, is a type of neural network. It takes numbers as input and transforms them in stages called **layers**. Each layer passes its results to the next. Following the numbers from input to output is called a **forward pass**.\n\nThink of two input numbers as two measurements of one item. The first layer combines those measurements to make an intermediate value. The second layer uses that intermediate value to produce an output score. You can trace the calculation one step at a time once you have the input, weights, and biases.\n\n## A tiny example\n\nStart with the input row [2, 3]. Its **shape** is 1 × 2 because it has one row and two columns.\n\n1. **Combine the inputs.** Give the first layer one column of weights, with 1 above −1. The weight column has shape 2 × 1. Each weight tells you how much of the corresponding input to use. Multiply the matching entries and add them: 2 × 1 + 3 × (−1) = −1. The result is a 1 × 1 row containing [−1].\n2. **Add a bias and apply ReLU.** A bias is a number added to the weighted sum. With bias [2], the result is [1]. ReLU keeps positive numbers and turns negative numbers into zero, so it leaves [1] as it is. This intermediate result is called the **hidden activation**. Both operations keep the shape at 1 × 1.\n3. **Compute the output score.** The second layer takes [1], multiplies it by the weight 3, and adds a bias of −1. That gives [2], still shaped 1 × 1. This raw output score is called a **logit**.\n\nThe graph in the earlier lesson is a record of these steps. Each arrow shows where a result goes next. When you trace a graph yourself, write down both the **numbers** at each step and their **shape**. The numbers tell you what the layer computed. The shape tells you how many rows and columns it passes along.",
        "source_references": [
          {
            "source_id": "web-e19ea7cbd1dc6d77827acf65",
            "title": "Backpropagation",
            "institution": "Dive into Deep Learning",
            "url": "https://d2l.ai/chapter_multilayer-perceptrons/backprop.html",
            "locator": "Public page excerpt"
          }
        ],
        "source_use": {
          "web-e19ea7cbd1dc6d77827acf65": "public page excerpt"
        },
        "handoff": {
          "assignment_revision": 1,
          "strategy_id": "guided_practice",
          "strategy_version": 2,
          "supplied_source_count": 1,
          "prior_evidence_count": 0,
          "observation_count": 1,
          "advisory_action": "continue",
          "evidence_types": [
            "difficulty"
          ],
          "next_strategy_id": null,
          "strategy_change_signal": null,
          "strategy_change_evidence_count": 0
        }
      },
      {
        "turn_id": "4ba9f262-b966-444f-83a2-3ce5191d2688",
        "objective_id": "trace-mlp-computations",
        "learner_input": "ok but the way you''re explaining doesn''t make sense at all. i need a more graphical understanding of what''s happening",
        "reply": "## Follow one row through the network\n\nThink of each bracket as a row of boxes. The arrows show what happens to those boxes. In this example, the first layer turns **two input boxes into one hidden box**. The second layer uses that hidden box to make **two output scores**.\n\n```text\nINPUT                  [ 2 | 3 ]   1 × 2\n                           │  × weight column [1, −1]ᵀ  (2 × 1)\n                           ▼\nWEIGHTED SUM             [ −1 ]    1 × 1   (2×1 + 3×(−1))\n                           │  + bias [2]  (1 × 1)\n                           ▼\nBEFORE ReLU              [  1 ]    1 × 1\n                           │  ReLU keeps the positive entry\n                           ▼\nHIDDEN ACTIVATION        [  1 ]    1 × 1\n                           │  × weight row [3 | −2]  (1 × 2)\n                           ▼\nWEIGHTED SCORES        [ 3 | −2 ]  1 × 2\n                           │  + bias [−1 | 1]  (1 × 2)\n                           ▼\nOUTPUT LOGITS          [ 2 | −1 ]  1 × 2\n```\n\nLook at the two multiplication arrows. At the first, **one weight column** combines both input entries into **one result box**. At the second, **two weight columns** each use the same hidden entry to make **one score apiece**. The bias arrows add to boxes that are already there, and ReLU acts inside each box.\n\n## Try tracing a change\n\nKeep the diagram beside you and change the first bias to [3]. Trace from **BEFORE ReLU** down to **OUTPUT LOGITS**. Write the numbers and shape at each box along that path, and explain why the second multiplication produces two scores.",
        "source_references": [
          {
            "source_id": "web-e19ea7cbd1dc6d77827acf65",
            "title": "Backpropagation",
            "institution": "Dive into Deep Learning",
            "url": "https://d2l.ai/chapter_multilayer-perceptrons/backprop.html",
            "locator": "Public page excerpt"
          }
        ],
        "source_use": {
          "web-e19ea7cbd1dc6d77827acf65": "public page excerpt"
        },
        "handoff": {
          "assignment_revision": 1,
          "strategy_id": "guided_practice",
          "strategy_version": 2,
          "supplied_source_count": 1,
          "prior_evidence_count": 1,
          "observation_count": 2,
          "advisory_action": "reconsider_strategy",
          "evidence_types": [
            "learner_preference",
            "difficulty"
          ],
          "next_strategy_id": "worked_example",
          "strategy_change_signal": "learner_request",
          "strategy_change_evidence_count": 0
        }
      }
    ],
    "summary": null,
    "objective_summaries": []
  },
  "objective": {
    "id": "trace-mlp-computations",
    "course_id": "neural-network-foundations",
    "topic_ids": [
      "topic-mlp-forward"
    ],
    "outcome_ids": [
      "outcome-network-computation"
    ],
    "statement": "Trace a numerical input through a small MLP and account for each intermediate shape.",
    "depth": "apply",
    "priority": "mandatory",
    "demonstration": {
      "task_form": "Annotate a two-layer computational graph with matrix dimensions and calculate its intermediate activations and output logits.",
      "reasoning_required": true
    },
    "sources": [
      {
        "source_id": "web-e19ea7cbd1dc6d77827acf65",
        "title": "Backpropagation",
        "institution": "Dive into Deep Learning",
        "url": "https://d2l.ai/chapter_multilayer-perceptrons/backprop.html",
        "locator": "Public page excerpt"
      }
    ]
  },
  "assignment": [
    {
      "course_id": "neural-network-foundations",
      "objective_ids": [
        "trace-mlp-computations",
        "score-next-token-prediction",
        "derive-gradient-update"
      ],
      "action": "study",
      "reason": "Start as planned with the required objectives in syllabus order.",
      "evidence_refs": []
    }
  ],
  "assignment_revision": 1,
  "strategy": {
    "id": "worked_example",
    "version": 2,
    "instructions": "Walk through an analogous problem and ask the learner to explain why a key step works. Leave a step for the learner to complete as support fades, then offer a fresh task to try without help. Preserve which activities received help and keep the pending exercise''s solution private."
  },
  "strategy_changes": [
    {
      "objective_id": "trace-mlp-computations",
      "turn_id": "4ba9f262-b966-444f-83a2-3ce5191d2688",
      "previous": {
        "id": "guided_practice",
        "version": 2,
        "instructions": "Ask for an attempt on a task aligned to the objective. Give feedback about the specific step or reasoning in the learner''s work and suggest one next move. After assisted practice, offer a fresh task without cues."
      },
      "selected": {
        "id": "worked_example",
        "version": 2,
        "instructions": "Walk through an analogous problem and ask the learner to explain why a key step works. Leave a step for the learner to complete as support fades, then offer a fresh task to try without help. Preserve which activities received help and keep the pending exercise''s solution private."
      },
      "signal": "learner_request",
      "reason": "The learner asked for a different teaching approach.",
      "evidence_ids": []
    }
  ],
  "pending_exercise": {
    "id": "4ba9f262-b966-444f-83a2-3ce5191d2688-exercise",
    "objective_id": "trace-mlp-computations",
    "prompt": "Use X = [2 | 3], W₁ = [1, −1]ᵀ, first bias [3], ReLU, W₂ = [3 | −2], and output bias [−1 | 1]. Starting at the result of adding the first bias, trace the path through ReLU, the second multiplication, and the output bias addition. Give the numbers and shape at each of these four nodes and explain why the second multiplication produces two scores.",
    "assistance_history": []
  },
  "pending_exercise_fresh": true,
  "seen_practice_exercise_ids": [
    "4ba9f262-b966-444f-83a2-3ce5191d2688-exercise"
  ],
  "seen_practice_prompts": [
    "trace-mlp-computations:870a3a298df5cebd7db50ceac70dffc447117be78d26631d5477afdee5c9ea0e"
  ],
  "advance_suggestion": null,
  "remediation": null,
  "remediation_feedback_by_objective": {},
  "familiarity_question": null,
  "familiarity_question_ids": [],
  "skipped_instruction_objective_ids": [],
  "familiarity_note": null,
  "ready_for_assessment": false,
  "course_complete": false
}');

COMMIT;
