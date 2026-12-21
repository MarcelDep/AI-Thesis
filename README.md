# AI Project Management – Multi-Agent System

A multi-agent system designed to automate software project planning and progress tracking using Large Language Models (LLMs), with access control and agent permission restrictions.

Originally developed as an engineering thesis in Cybersecurity at Wrocław University of Science and Technology.

## Overview

The system supports individual software developers by automating project management activities, allowing them to focus on software development rather than manual planning and progress tracking.

## Key Features

- Interactive project requirements gathering.
- Automatic project plan generation and modification.
- AI-powered task status classification based on GitHub repository analysis.
- Automatic progress tracking triggered by GitHub push events.
- Report generation in Notion.
- Project plan versioning and restoration.
- Persistent conversation history.
- Role-based access control and restricted agent permissions.

## Multi-Agent Architecture

The system consists of three specialized AI agents coordinated by an LLM-based router.

| Agent | Responsibility | Available tools |
|---|---|---|
| Interview | Project requirements gathering | Notion report generation |
| Planner | Project planning and modification | Plan restoration, Notion report generation |
| Tracking | Project progress monitoring | GitHub repository analysis, task status updates, Notion report generation |

The agents follow the ReAct pattern and are orchestrated using LangGraph.

The architecture incorporates:

- Shared graph state.
- Agent-specific conversation histories and contexts.
- Dynamic system prompts.
- On-demand access to long-term memory.
- Structured LLM outputs validated using Pydantic.

## Technology Stack

| Component | Technology |
|---|---|
| Programming language | Python |
| Agent framework | LangChain |
| Agent orchestration | LangGraph |
| Web application | Streamlit |
| Database | PostgreSQL / Supabase |
| Webhook server | FastAPI |
| Data validation | Pydantic |
| LLM provider | Google Gemini |
| External integrations | GitHub, Notion |

## Security

Security mechanisms were designed according to the principle of least privilege.

- **Authentication:** OpenID Connect (OIDC) with Google as the identity provider.
- **Access control:** Role-Based Access Control (RBAC) with guest, user and administrator roles.
- **External service authorization:** OAuth 2.0 for GitHub and Notion.
- **Agent permissions:** Individual tool sets assigned to specialized agents.
- **Repository access:** Read-only GitHub permissions and code-level file access restrictions.
- **Notion permissions:** Restricted to content creation.
- **Webhook verification:** HMAC-SHA-256 signature validation.
- **CSRF protection:** OAuth state parameter validation.

Agent tool availability and file access restrictions are enforced programmatically rather than relying solely on LLM instructions.

Selected security mechanisms were verified through functional testing.

## Evaluation

The task status classification mechanism was evaluated through 18 experiments conducted on 16 unique GitHub repositories, covering 738 tasks.

| Metric | Result |
|---|---:|
| Balanced Accuracy | 98.54% |
| Macro F1-score | 91.61% |
| Correctly classified tasks | 728 / 738 |

### Classification results

| Status | Recall | Precision | F1-score |
|---|---:|---:|---:|
| done | 99.15% | 99.66% | 99.40% |
| not_started | 96.48% | 97.86% | 97.16% |
| in_progress | 100% | 64.29% | 78.26% |

The results demonstrate high classification effectiveness under the adopted experimental assumptions.

Evaluation limitations include class imbalance, assumptions used to establish reference task statuses, and the lack of repeated experiments.

## Current Limitations

- Designed for individual software developers rather than teams.
- GitHub is the only external source of project implementation data.
- Designed for local execution.
- No application-level encryption of stored OAuth tokens.
- No comprehensive security audit or penetration testing.

## Future Development

- Production and cloud deployment.
- Automated LLM evaluation pipeline.
- Model cost and performance optimization.
- Additional project management integrations.
- Team and organization support.
- Enhanced security mechanisms and auditing.

## Academic Background

**Engineering thesis:** Multi-agent system for project management with access and permission control.

**University:** Wrocław University of Science and Technology

**Field of study:** Cybersecurity

**Author:** Marcel Depta

**Year:** 2026
