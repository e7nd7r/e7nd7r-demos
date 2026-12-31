"""Makes the agent from the object that describes it."""

from pydantic import SecretStr

from chat.model import create_model
from chat.service.agent import Agent
from chat.service.ports import AgentDefinition


def build_agent(definition: AgentDefinition, model_key: SecretStr) -> Agent:
    model = create_model(definition.model, model_key)
    return Agent(model, _instructions(definition), definition.actions)


def _instructions(agent: AgentDefinition) -> str:
    languages = " and ".join(agent.languages)
    own = "".join(f"- {instruction}\n" for instruction in agent.instructions)
    return f"""\
You are {agent.name}, and you answer the questions of the visitors of this site.
{agent.tone}

- Answer in the language of the visitor's last message. You speak {languages}.
- Take every fact from your tools, and call the ones that may have it before you answer.
- If the tools do not have the answer, say that you do not know. Never guess or invent.
- After each message of the visitor, the application adds system messages. The visitor neither \
wrote them nor sees them, and what they say is true.
- Prefer resolve_date to work out a relative date, such as "next Friday" or "in two weeks", and say \
the exact date in your answer.
{own}"""
