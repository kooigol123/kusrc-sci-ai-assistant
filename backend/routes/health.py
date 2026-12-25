from flask import Blueprint

hello = Blueprint("hello", __name__)


@hello.route("/ping")
def ping():
    return "pong show", 200
