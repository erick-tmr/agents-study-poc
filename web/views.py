from django.http import HttpRequest, HttpResponse
from django.shortcuts import render


# demo: this comment is authorized
def home(request: HttpRequest) -> HttpResponse:
    # render the home page
    return render(request, "web/home.html")
