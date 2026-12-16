"""Expose controller actions through the same model transport as shell actions (v4)."""
import json
from types import SimpleNamespace

from minisweagent.models.litellm_model import LitellmModel
from minisweagent.models.utils.actions_toolcall import BASH_TOOL, parse_toolcall_actions


CONTROLLER_TOOL = {
    'type': 'function',
    'function': {
        'name': 'ioi',
        'description': 'Read or update the agent obligation graph and review the current patch.',
        'parameters': {
            'type': 'object',
            'properties': {
                'verb': {'type': 'string', 'enum': ['memory', 'search', 'seed', 'plan', 'extend',
                                                   'diff', 'verify', 'unresolved']},
                'payload': {'type': 'object', 'description': 'Fields for the selected action, or an empty object.'},
            },
            'required': ['verb', 'payload'],
            'additionalProperties': False,
        },
    },
}


CONTROLLER_FORMAT_ERROR = """Tool call error: {{ error }}
Send one tool call with a complete JSON argument object. Use ioi for a controller
action, for example {"verb":"memory","payload":{}}, or bash for a shell action,
for example {"command":"pwd"}.
Submit with bash and the command echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT.
"""


class ControllerModel(LitellmModel):
    def __init__(self, *, with_controller, **kwargs):
        super().__init__(**kwargs)
        self.with_controller = with_controller

    def _query(self, messages, **kwargs):
        if not self.with_controller:
            return super()._query(messages, **kwargs)
        import litellm
        return litellm.completion(
            model=self.config.model_name,
            messages=messages,
            tools=[BASH_TOOL, CONTROLLER_TOOL],
            **(self.config.model_kwargs | kwargs),
        )

    def _parse_actions(self, response):
        if not self.with_controller:
            return super()._parse_actions(response)
        choice = response.choices[0]
        original = choice.message.tool_calls or []
        normalized = []
        controller_calls = set()
        for call in original:
            if call.function.name != 'ioi':
                normalized.append(call)
                continue
            try:
                data = json.loads(call.function.arguments)
            except (TypeError, ValueError):
                error = 'Invalid ioi argument JSON. Send a complete object with verb and payload.'
                command = 'ioi invalid_payload ' + json.dumps({'reason': error})
                function = SimpleNamespace(name='bash', arguments=json.dumps({'command': command}))
            else:
                if isinstance(data, dict) and set(data) == {'VERB', 'PAYLOAD'}:
                    data = {'verb': data['VERB'], 'payload': data['PAYLOAD']}
                verb = data.get('verb') if isinstance(data, dict) else None
                payload = data.get('payload') if isinstance(data, dict) else None
                error = 'Send the action fields as a JSON object in payload.'
                if isinstance(payload, str):
                    try:
                        payload = json.loads(payload)
                    except json.JSONDecodeError as invalid:
                        payload = None
                        error = (f'Invalid JSON in quoted payload at line {invalid.lineno}, '
                                 f'column {invalid.colno}: {invalid.msg}. Send payload as an object.')
                command = (
                    'ioi ' + verb + ' ' + json.dumps(payload)
                    if isinstance(verb, str) and verb.isidentifier() and isinstance(payload, dict)
                    else 'ioi invalid_payload ' + json.dumps({'reason': error})
                )
                function = SimpleNamespace(name='bash', arguments=json.dumps({'command': command}))
            normalized.append(SimpleNamespace(id=call.id, function=function))
            controller_calls.add(call.id)
        actions = parse_toolcall_actions(
            normalized,
            format_error_template=CONTROLLER_FORMAT_ERROR,
            template_kwargs={'finish_reason': choice.finish_reason},
        )
        for action in actions:
            if action.get('tool_call_id') in controller_calls:
                action['controller_tool'] = True
        return actions
