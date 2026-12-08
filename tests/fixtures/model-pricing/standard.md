# Synthetic pricing document

### Batch pricing data
| Model | Input | Output | Cached input |
| --- | --- | --- | --- |
| gpt-6.2-sol | $999 | $999 | $999 |
| batch-only | $999 | $999 | $999 |

### Standard pricing data
| Model | Short context input | Short context output | Short context cached input | Short context 30m write | Short context 12h write | Long context input | Long context output | Long context cached input | Long context 30m write | Long context 12h write |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gpt-6.2-sol | $2 | $10 | $0.1 | $2.5 | $5 | $4 | $15 | $0.2 | $5 | $10 |
| gpt-6.2-astra | $8 | $40 | $0.4 | $10 | $20 | $16 | $60 | $0.8 | $20 | $40 |
| gpt-6-luna | $0.1 | $0.5 | $0.01 | $0.125 | $0.25 | $0.2 | $0.75 | $0.02 | $0.25 | $0.5 |
| gpt-5.5 (<272K context length) | $5 | $30 | $0.5 | - | - | $10 | $45 | $1 | - | - |
| Model | Input | Output | Cached input |
| --- | --- | --- | --- |
| legacy | $1.25 | $10 | $0.125 |
| no-cache | $1 | $2 | - |

### Fast pricing data
| Model | Input | Output | Cached input |
| --- | --- | --- | --- |
| gpt-6.2-sol | $777 | $777 | $777 |
| fast-only | $777 | $777 | $777 |

## Specialized
| Model | Input | Output | Cached input |
| --- | --- | --- | --- |
| specialized-only | $888 | $888 | $888 |
