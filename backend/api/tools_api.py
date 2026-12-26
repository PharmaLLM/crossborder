from fastapi import APIRouter, Query
from pydantic import BaseModel
from loguru import logger

router = APIRouter(prefix="/api/tools", tags=["tools"])


class ToolCallRequest(BaseModel):
    name: str
    args: dict = {}


@router.get("/call")
async def call_tool_get(
    name: str = Query(..., description="Tool function name"),
    args: str = Query("{}", description="JSON encoded arguments"),
):
    import json
    from services.tools import TOOL_FUNCTIONS

    tool_func = TOOL_FUNCTIONS.get(name)
    if not tool_func:
        return {"error": f"Tool '{name}' not found", "available_tools": list(TOOL_FUNCTIONS.keys())}

    try:
        parsed_args = json.loads(args) if isinstance(args, str) else args
    except json.JSONDecodeError:
        return {"error": f"Invalid JSON in args: {args}"}

    try:
        result = tool_func(**parsed_args)
        if isinstance(result, dict):
            return result
        return {"result": result}
    except TypeError as e:
        return {"error": f"Argument error: {str(e)}", "tool": name, "args_received": parsed_args}
    except Exception as e:
        logger.error(f"Tool call error [{name}]: {e}")
        return {"error": str(e), "tool": name}


@router.post("/call")
async def call_tool_post(request: ToolCallRequest):
    from services.tools import TOOL_FUNCTIONS

    tool_func = TOOL_FUNCTIONS.get(request.name)
    if not tool_func:
        return {"error": f"Tool '{request.name}' not found", "available_tools": list(TOOL_FUNCTIONS.keys())}

    try:
        result = tool_func(**request.args)
        if isinstance(result, dict):
            return result
        return {"result": result}
    except TypeError as e:
        return {"error": f"Argument error: {str(e)}", "tool": request.name, "args_received": request.args}
    except Exception as e:
        logger.error(f"Tool call error [{request.name}]: {e}")
        return {"error": str(e), "tool": request.name}


@router.get("/list")
async def list_tools():
    from services.tools import TOOL_FUNCTIONS
    return {"tools": list(TOOL_FUNCTIONS.keys()), "count": len(TOOL_FUNCTIONS)}
