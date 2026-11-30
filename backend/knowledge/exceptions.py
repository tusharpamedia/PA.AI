from rest_framework.views import exception_handler


def knowledge_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None
    data = response.data
    if isinstance(data, dict) and set(data.keys()) == {"detail", "errors"}:
        return response
    if isinstance(data, dict) and list(data.keys()) == ["detail"]:
        response.data = {"detail": data["detail"], "errors": {}}
        return response
    if isinstance(data, dict):
        response.data = {"detail": "Validation failed.", "errors": data}
        return response
    if isinstance(data, list):
        response.data = {"detail": "Request failed.", "errors": {"non_field_errors": data}}
        return response
    response.data = {"detail": "Request failed.", "errors": {}}
    return response
