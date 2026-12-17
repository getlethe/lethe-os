"""What Lethe's own programs share: the look, and a few dialogs."""
import threading

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

CSS = b"""
.lethe-title { font-size: 24px; font-weight: 300; }
.lethe-dim { opacity: 0.65; }
"""


def style():
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def label(text, css=None, **options):
    widget = Gtk.Label(label=text, xalign=options.pop("xalign", 0), **options)
    widget.set_line_wrap(True)
    if css:
        widget.get_style_context().add_class(css)
    return widget


def button(text, action, icon=None, tip=None, suggested=False):
    widget = Gtk.Button(label=text) if text else Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
    widget.set_tooltip_text(tip)
    if suggested:
        widget.get_style_context().add_class("suggested-action")
    widget.connect("clicked", lambda _: action())
    return widget


def message(parent, text, detail=""):
    box = Gtk.MessageDialog(transient_for=parent, modal=True, buttons=Gtk.ButtonsType.CLOSE, text=text)
    box.format_secondary_text(detail)
    box.run()
    box.destroy()


def confirm(parent, text, detail="", yes="OK"):
    box = Gtk.MessageDialog(transient_for=parent, modal=True, text=text)
    box.format_secondary_text(detail)
    box.add_button("Cancel", Gtk.ResponseType.CANCEL)
    box.add_button(yes, Gtk.ResponseType.OK)
    answer = box.run()
    box.destroy()
    return answer == Gtk.ResponseType.OK


def choose_file(parent, title, save=False, folder=None, name=None, many=False):
    action = Gtk.FileChooserAction.SAVE if save else Gtk.FileChooserAction.OPEN
    dialog = Gtk.FileChooserDialog(title=title, transient_for=parent, action=action)
    dialog.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Save" if save else "Open", Gtk.ResponseType.OK)
    dialog.set_select_multiple(many)
    if folder:
        dialog.set_current_folder(folder)
    if save:
        dialog.set_do_overwrite_confirmation(True)
        if name:
            dialog.set_current_name(name)
    chosen = []
    if dialog.run() == Gtk.ResponseType.OK:
        chosen = dialog.get_filenames()
    dialog.destroy()
    return chosen if many else (chosen[0] if chosen else None)


def in_background(work, done):
    """Run work() off the main loop, then done(result) on it."""
    def run():
        result = work()
        GLib.idle_add(lambda: done(result) and False)
    threading.Thread(target=run, daemon=True).start()


def shortcuts(window, keys):
    """keys: {"<Primary>s": action}. Not an AccelGroup: GTK never activates one for a bare arrow key."""
    wanted = {Gtk.accelerator_parse(spec): action for spec, action in keys.items()}

    def press(_, event):
        key = Gdk.keyval_to_lower(event.keyval)
        mods = event.state & Gtk.accelerator_get_default_mod_mask()
        action = wanted.get((key, mods))
        if not action and mods == Gdk.ModifierType.SHIFT_MASK:  # "+" needs Shift
            action = wanted.get((key, Gdk.ModifierType(0)))
        if action:
            action()
        return bool(action)

    window.connect("key-press-event", press)


def window(title, width, height, icon):
    style()
    win = Gtk.Window(title=title, icon_name=icon)
    win.set_default_size(width, height)
    win.set_position(Gtk.WindowPosition.CENTER)
    return win


def header(win, title, subtitle=None):
    bar = Gtk.HeaderBar(title=title, show_close_button=True)
    if subtitle:
        bar.set_subtitle(subtitle)
    win.set_titlebar(bar)
    return bar
