"""Graphical interface (practical 16).

gui/viewmodels  - MVVM ViewModels: plain Python, no Qt import. They hold
                  the screen state, expose commands and raise events;
                  the whole logic is tested without a window.
gui/qt          - PyQt6 Views: widgets that bind to the ViewModels.

Model = the existing layers (core, services, data); the GUI adds no
business logic of its own.
"""
