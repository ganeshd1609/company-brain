# Company Brain — How the project works

**Company Brain helps AI agents understand how a company operates.** It brings together company records, policies and step-by-step procedures so an agent can propose work and explain which rules apply.

Think about a new employee joining a support team. Before handling a refund, they need to know where to find the order, which policy applies, how to check eligibility and when to involve a manager. Company Brain aims to give an AI agent that same organizational knowledge.

The current prototype uses a fictional retailer called TechMart. You can browse procedures, generate plans and compile instructions for agents. A separate Python workflow checks refund requests against sample orders and policy rules. **Neither planner moves money or changes business records.**

## 1. The problem

Imagine a customer asks for a ₹75,000 refund. A support agent needs answers to several questions before taking action.

- Can we verify the customer and confirm that the order belongs to them?
- Was the product delivered within the return window? Is it returnable?
- Has the company already refunded this order?
- Which policy applies, and who can approve the amount?
- Which system should issue the refund?
- Who updates the ticket, informs the customer and records the decision?

The answers may be spread across order records, policy documents, internal messages and business software. Company Brain organizes that information into knowledge an agent can retrieve, rules it can evaluate and procedures it can follow.

## 2. How the system fits together

The prototype has three paths. The desktop browser connects to the skills API. The knowledge services and the data-backed refund workflow can be run separately from Python.

```text
Company documents, emails, tickets, events and records
    ├── Ingestion → PostgreSQL + pgvector → Semantic search
    └── Selected records + refund relationships → Neo4j graph

React workspace → FastAPI → YAML skill library
                               ├── Generic planner → Plan for review
                               └── Compiler → SKILL.md

TechMart customer and order records
    └── Validation → Refund rules + refund skill → Decision and plan
```

The longer-term design connects those paths so an agent can use evidence from company systems when proposing work.

```text
Customer or employee request
             ↓
AI agent selects a company skill
             ↓
Company Brain retrieves evidence and evaluates policy
             ↓
Proposed plan → Permission checks → Human approval when required
             ↓
Authorized business tools → Recorded outcome and audit history
```

Automatic skill selection, live approvals, tool execution and operational audit history are planned capabilities.

## 3. Six core components

### Knowledge base

The knowledge base makes company information searchable by meaning. For example, a support agent might ask, “What is our policy for refunding expensive products?” A relevant policy may use the phrase “manager approval” without mentioning expensive products.

The ingestion code reads text, Markdown, JSON and CSV files, skips previously ingested content and splits documents into overlapping passages. Gemini generates numerical representations called embeddings. PostgreSQL with pgvector stores them and ranks passages by similarity to a search query.

### Knowledge graph

Neo4j stores relationships between records. A graph can connect an order to the policy that governs it and the role responsible for an approval.

```text
Customer ──placed──→ Order ──subject to──→ Refund policy
                                               │
                                            contains
                                               ↓
                                         Approval rule
                                               │
                                            requires
                                               ↓
                                  Customer Operations Manager
```

The graph loader also represents employees, processes, tasks, skills and tools. The current refund workflow reads JSON records directly. The web interface does not yet query the graph.

### Policy engine

The Python rule engine determines whether a refund should be rejected or requires approval. The TechMart service checks the underlying order records first. Together they implement key parts of [TechMart's refund policy v2.1](data/documents/refund_policy_v2.1.md).

| Situation | Decision |
| --- | --- |
| Eligible ₹20,000 refund | Within the automatic approval threshold |
| Eligible ₹50,000 refund | Still within the threshold |
| Eligible ₹75,000 refund | Customer Operations Manager approval required |
| Delivery was 45 days ago | Rejected because the 30-day window has closed |
| Order already refunded | Rejected to prevent a duplicate refund |

An amount within the threshold still has to pass the eligibility checks. No decision triggers a payment.

### Skill library

A **skill** is a reusable procedure. Its YAML definition can describe required inputs, expected outputs, tools, constraints, risk level and ordered steps.

| Skill | What it describes | Status |
| --- | --- | --- |
| [Process customer refund](skills/process_refund.yaml) | Verify a request, evaluate policy, obtain approval and document the outcome | Active definition |
| [Employee onboarding](skills/employee_onboarding.yaml) | Retrieve HR policy, validate an employee, prepare a checklist, create tasks and notify the team | Draft definition |

The compiler turns a definition into a reusable Markdown instruction file such as [the generated refund skill](skills/generated/process-refund/SKILL.md). Compilation writes the instructions to disk. It does not run the procedure.

### Execution planner

The web planner builds a proposal from a selected skill. It checks for missing inputs and, when supplied, compares available tool names with those required by the steps. A result of `ready_for_review` means those checks passed. It says nothing about whether the customer qualifies for a refund.

The separate refund planner uses the TechMart rules and can stop at `pending_approval`. The full refund procedure describes nine steps.

1. Validate the customer.
2. Retrieve the order.
3. Check refund eligibility.
4. Evaluate the refund policy.
5. Request manager approval when required.
6. Issue the authorized refund.
7. Update the support ticket.
8. Notify the customer.
9. Record the outcome for audit.

The planner can list a step without performing it. When approval is outstanding, the specialized plan stops at step 5.

### Governance and execution

The planned runtime will verify the identity and permissions of users and agents, collect approvals and allow only authorized tools to act. It will also need to prevent duplicate actions during retries, recover from failures and preserve an audit history of decisions and outcomes.

## 4. A ₹75,000 refund from start to finish

> I want a refund for my order ORD-18291.

In the [sample orders](data/company/orders.json), customer `CUST-1001` bought a ₹75,000 Professional Laptop. It was delivered on 10 September 2026, is returnable and has no prior refund. The example evaluates the request on **20 September 2026**, ten days after delivery.

| Step | What happens | Current capability |
| --- | --- | --- |
| 1 | Recognize the customer's message as a refund request | Planned |
| 2 | Select the refund skill | Manual selection in the UI. Automatic selection is planned |
| 3 | Look up the customer and order and check ownership | Implemented in Python |
| 4 | Retrieve the applicable policy and cite its version | Search exists separately. The workflow uses coded rules |
| 5 | Check delivery date, returnability and prior refund status | Implemented in Python |
| 6 | Compare ₹75,000 with the ₹50,000 approval threshold | Implemented in Python |
| 7 | Pause and obtain manager approval | The planner pauses. A live approval queue is planned |
| 8 | Issue the approved refund | Planned |
| 9 | Update the support ticket and notify the customer | Planned |
| 10 | Record the evidence, approval and outcome in an audit history | Planned |

**Expected result for this example:** the order passes the basic eligibility checks, but the amount requires manager approval. The data-backed workflow returns `pending_approval`. No refund is issued.

To try the fixed-date example, follow the [local setup guide](AGENT.md), then run this command from `backend/` with the virtual environment active.

```powershell
python -m app.services.refund_workflow
```

## 5. What is implemented today?

| Capability | Current status |
| --- | --- |
| Synthetic TechMart dataset and document ingestion | Implemented |
| Gemini embeddings, vector storage and semantic search | Implemented as backend modules |
| Neo4j graph setup and sample data loading | Implemented as backend modules |
| Refund eligibility and policy evaluation | Implemented in the separate Python workflow |
| YAML skills, validation, registry and Markdown compilation | Implemented |
| Generic execution planning | Implemented through FastAPI |
| React dashboard, skill browser and plan review | Implemented |
| Live knowledge search and graph explorer | Planned. The Knowledge page currently explains these features |
| Automatic skill selection and policy-aware web planning | Planned |
| Authentication, human approvals and tool execution | Planned |
| Operational audit history and failure recovery | Planned |

These labels describe the source code. End-to-end verification is still outstanding. See [tasks.md](tasks.md) for the phased roadmap and verification checklist.

## 6. Future applications

Different departments could share the same knowledge services while maintaining their own procedures, access rules and approval requirements.

| Department | Example workflows |
| --- | --- |
| Human resources | Employee onboarding and leave requests |
| Finance | Invoice verification and expense approvals |
| Customer support | Refunds, complaints and escalations |
| Sales | Discount approvals and quotations |
| IT | Access requests and incident management |
| Operations | Procurement and inventory management |

## 7. How this differs from a basic chatbot

A chatbot can explain a refund policy. For a support team handling a specific order, the next questions are whether the policy applies, who can authorize the next step and how to prove what happened.

| Capability | Basic question-and-answer chatbot | Company Brain's intended role |
| --- | --- | --- |
| Answer questions | Generate a conversational response | Ground the response in company sources |
| Use internal records | Rely on information supplied in context | Retrieve the relevant records with access checks |
| Understand relationships | Infer links from supplied text | Follow stored links between orders, policies and roles |
| Apply business rules | Explain a rule | Evaluate the facts against the rule |
| Follow procedures | Suggest next steps | Build a repeatable plan from a versioned skill |
| Manage approvals | Describe who should approve | Pause and verify an authorized decision |
| Perform business actions | Provide instructions | Invoke permitted tools after checks pass |
| Support audits | Retain a conversation if configured | Record evidence, decisions and action outcomes |

The final column describes the product vision. The implementation table above identifies which capabilities are available today.

## 8. The long-term vision

| Participant | Responsibility |
| --- | --- |
| Language model | Interpret requests and explain results |
| Company Brain | Supply organizational knowledge, procedures and rules |
| AI agent | Coordinate work through the appropriate skill |
| Business tools | Carry out permitted actions in company systems |
| Human manager | Exercise oversight and decide requests that need approval |

**The goal is to help AI agents understand how a company operates, follow its procedures and carry out authorized work with a record of how each decision was made.**
