from django.urls import path
from . import views

urlpatterns = [
    path('analyze/', views.predict_sand, name='predict_sand'),
]
