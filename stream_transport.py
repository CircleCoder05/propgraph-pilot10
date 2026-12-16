"""Preserve tool-call boundaries from gateway SSE indexes.

No JSON repair, dropping calls, command rewriting or tool execution occurs here.
"""
import json,time
from pathlib import Path
import litellm

def assemble_stream(stream,messages,log_path,key):
    start=time.monotonic();chunks=[]
    path=Path(log_path);path.parent.mkdir(parents=True,exist_ok=True)
    try:
        with path.open('w') as log:
            for chunk in stream:
                if time.monotonic()-start>300:
                    raise TimeoutError('stream exceeded 300 second request limit')
                chunks.append(chunk)
                raw=json.dumps(chunk.model_dump(mode='json')).replace(key,'[REDACTED]')
                log.write(raw+'\n');log.flush()
        response=litellm.stream_chunk_builder(chunks,messages=messages)
        if response is None:raise ValueError('empty stream completion')
        return response
    finally:
        close=getattr(stream,'close',None)
        if close:close()
