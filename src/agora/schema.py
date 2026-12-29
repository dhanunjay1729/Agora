"""Strict Vercel response formats shared by evaluation and live generation."""


def schema(review):
    def obj(**fields):
        return dict(
            type="object", properties=fields, required=list(fields), additionalProperties=False
        )

    def enum(s):
        return dict(type="string", enum=s.split())

    def array(item):
        return dict(type="array", items=item)

    string = dict(type="string")
    if review:
        item = obj(
            id=dict(type="integer"),
            reason=string,
            support=enum("supported contradicted unsupported"),
            role=enum("answer context dependent irrelevant"),
        )
        spec = obj(checks=array(item))
    else:
        spec = obj(
            claims=array(
                obj(
                    kind=enum("documented interpretation quote"),
                    text=string,
                    citations={**array(string), "minItems": 1},
                )
            )
        )
    return dict(
        type="json_schema",
        json_schema=dict(name="review" if review else "draft", strict=True, schema=spec),
    )
