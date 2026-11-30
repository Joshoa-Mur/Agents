from pydantic import ValidationError


TOOLS = {}


def register(fn, args_model, description):
    name = fn.__name__

    TOOLS[name] = {
        "fn" : fn,
        "name": name,
        "description": description,
        "args" : args_model,

        "schema" : {
            "type" : "function",
            "function": {
                "name" : name ,
                "description" : description,
                "parameters" : args_model.model_json_schema()
            }

        }
    }


def run_tool(call: dict) -> dict:
    """Исполняет один tool call в виде словаря (SDK-объект: call.model_dump()).

    Скиллы регистрируются при импорте project.tools. Результат возвращается
    целиком: обрезка может потерять итоговую сумму или статус согласования.
    """
    call_id = call.get("id", "") if isinstance(call, dict) else ""
    name = "неизвестный"

    try:
        if not isinstance(call_id, str) or not call_id:
            raise ValueError("нужен непустой id вызова")
        function = call["function"]
        name = function["name"]
        if not isinstance(name, str) or not name:
            raise ValueError("нужно имя инструмента")

        spec = TOOLS.get(name)
        if spec is None:
            result = f"Неизвестный инструмент: {name}."
        else:
            # JSON -> проверенный объект модели, включая date и Decimal.
            args = spec["args"].model_validate_json(function["arguments"])
            import os
            if name == 'knowledge_base' and os.getenv('KNOWLEDGE_TRANSPORT') == 'mcp':
                from project.mcp_client import call_knowledge_base
                result = call_knowledge_base(args.model_dump(mode='json'))
            else:
                result = spec["fn"](args)
    except ValidationError as error:
        # Не возвращаем input: там могут быть секреты. Имена полей помогают исправить вызов.
        fields = ', '.join('.'.join(map(str, item['loc'])) or 'JSON'
                           for item in error.errors(include_input=False))
        result = (f"Не удалось вызвать инструмент {name}: неверный JSON или аргументы. "
                  f"Проверьте поля: {fields}.")
    except (KeyError, TypeError, ValueError):
        result = f"Не удалось вызвать инструмент {name}: неверный формат вызова."
    except Exception as error:
        result = (
            f"Не удалось вызвать инструмент {name}: ошибка выполнения "
            f"({type(error).__name__})."
        )

    # При некорректном входе без id это диагностический результат, а не
    # сообщение, которое можно добавлять в API-историю без исправления вызова.
    return {
        "role": "tool",
        "tool_call_id": call_id if isinstance(call_id, str) else "",
        "content": str(result),
    }
