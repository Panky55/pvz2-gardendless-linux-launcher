#!/usr/bin/env python3
"""First-run setup and game launcher for the Flatpak."""
import os
from pathlib import Path
import subprocess
import threading

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gio, GLib, Gtk

from setup_game import (APP_ID, DATA, ELECTRON, GAME_RELEASES, HOST, LAUNCHER_REPO,
                        LAUNCHER_VERSION, TESTED, TESTED_SHA256, check_launcher_updates,
                        install, installed, installer_hash, untested_game)


def play(*args):
    if not installed():
        raise RuntimeError('Choose an installer before launching the game.')
    env = dict(os.environ, PVZ_INSTALL=str(DATA / 'current'))
    env.pop('ELECTRON_RUN_AS_NODE', None)
    result = subprocess.run(['zypak-wrapper', ELECTRON, HOST, *args], env=env)
    if result.returncode:
        raise RuntimeError(f'The game stopped with exit code {result.returncode}.')


class Launcher(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.busy = False

    def do_activate(self):
        if self.get_active_window():
            self.window.present()
            return
        self.window = Adw.ApplicationWindow(application=self, title='Gardendless Launcher',
                                            default_width=510, default_height=540)
        self.window.set_icon_name(APP_ID)
        self.window.connect('close-request', lambda *_: self.busy)
        view = Adw.ToolbarView()
        header = Adw.HeaderBar(show_title=False)
        view.add_top_bar(header)
        self.window.set_content(view)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, margin_start=24,
                      margin_end=24, margin_bottom=24, valign=Gtk.Align.CENTER)
        view.set_content(Gtk.ScrolledWindow(child=Adw.Clamp(child=box, maximum_size=490),
                                          hscrollbar_policy=Gtk.PolicyType.NEVER))
        box.append(Gtk.Image(icon_name=APP_ID, pixel_size=80))
        box.append(Gtk.Label(label='PvZ2 Gardendless', css_classes=['title-1']))
        self.message = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, lines=3,
                                 max_width_chars=52, css_classes=['dim-label'])
        box.append(self.message)
        self.spinner = Gtk.Spinner(visible=False)
        box.append(self.spinner)
        self.progressbar = Gtk.ProgressBar(show_text=True, visible=False, hexpand=True)
        box.append(self.progressbar)
        group = Adw.PreferencesGroup()
        box.append(group)
        self.build = Adw.ActionRow(title='Game files')
        self.choose = Gtk.Button(valign=Gtk.Align.CENTER)
        self.choose.connect('clicked', self.select_file)
        self.build.add_suffix(self.choose)
        group.add(self.build)
        self.updates = Adw.ActionRow(title='Launcher', subtitle=LAUNCHER_VERSION)
        self.check = Gtk.Button(label='Check for Updates', valign=Gtk.Align.CENTER)
        self.check.connect('clicked', self.check_clicked)
        self.updates.add_suffix(self.check)
        group.add(self.updates)
        self.launch = Gtk.Button(label='Launch Game', css_classes=['pill', 'suggested-action'])
        self.launch.connect('clicked', lambda *_: self.task(
            'Game running…', play, lambda _: None, hide_window_when_busy=True))
        box.append(self.launch)
        self.link = Gtk.LinkButton(uri=f'{GAME_RELEASES}/tag/v{TESTED}', label='Get the tested installer on GitHub',
                                   halign=Gtk.Align.CENTER)
        box.append(self.link)
        self.refresh()
        self.window.present()
        GLib.idle_add(self.check_game_build)

    def check_game_build(self):
        if not untested_game(self.state):
            return
        alert = Adw.AlertDialog(
            heading='Untested game build',
            body=(f"Your game ({self.state['version']}) was installed from a file with a different "
                  f'SHA-256 hash than the tested {TESTED} installer. You can still play, '
                  'but some features may not work.'))
        alert.add_response('close', 'Close')
        alert.set_close_response('close')
        alert.present(self.window)

    def refresh(self):
        self.state = installed()
        version = self.state['version'] if self.state else None
        self.build.set_subtitle(version or 'No game installed')
        self.choose.set_label('Replace…' if version else 'Choose Installer…')
        self.choose.set_sensitive(not self.busy)
        self.check.set_sensitive(not self.busy)
        self.launch.set_sensitive(not self.busy and bool(version))
        self.spinner.set_visible(self.busy)
        self.spinner.set_spinning(self.busy)
        if not self.busy:
            self.progressbar.set_visible(False)
            if not version:
                message = 'Choose your Windows setup .exe to get started. Setup needs 3 GiB free and extracts files without running the installer.'
            elif untested_game(self.state):
                message = 'Untested installer. This version may have compatibility issues.'
            else:
                message = 'Ready to play. The installer matches the tested build.'
            self.message.set_label(message)

    def task(self, message, work, done, show_spinner=True, hide_window_when_busy=False):
        self.busy = True
        self.progressbar.set_visible(False)
        self.refresh()
        self.message.set_label(message)
        self.spinner.set_visible(show_spinner)
        self.spinner.set_spinning(show_spinner)
        if hide_window_when_busy:
            self.window.set_visible(False)

        def finish(result, error):
            self.busy = False
            self.refresh()
            try:
                if error:
                    self.message.set_label(error)
                else:
                    done(result)
            finally:
                if hide_window_when_busy:
                    self.window.present()

        def worker():
            try:
                result = work()
            except Exception as exc:
                GLib.idle_add(finish, None, str(exc) or 'Operation failed.')
            else:
                GLib.idle_add(finish, result, None)
        threading.Thread(target=worker, daemon=True).start()

    def update_progress(self, message, completed=None, total=None):
        self.message.set_label(message)
        if completed is None or total is None:
            self.progressbar.set_visible(False)
            self.spinner.set_visible(False)
            self.spinner.set_spinning(False)
            return
        fraction = completed / total if total else 1.0
        fraction = min(1.0, max(0.0, fraction))
        self.progressbar.set_fraction(fraction)
        self.progressbar.set_text(f'{fraction:.0%}')
        self.progressbar.set_visible(True)
        self.spinner.set_visible(False)

    def select_file(self, _button):
        file_filter = Gtk.FileFilter(name='Windows installer (.exe)')
        file_filter.add_suffix('exe')
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(file_filter)
        dialog = Gtk.FileDialog(title='Choose the Gardendless Windows installer', filters=filters)
        dialog.open(self.window, None, self.selected)

    def selected(self, dialog, result):
        try:
            path = dialog.open_finish(result).get_path()
        except GLib.Error as exc:
            if not exc.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                self.message.set_label(exc.message)
            return
        if not path:
            self.message.set_label('Choose a local installer file.')
            return
        path = Path(path)
        self.task('Checking the installer’s SHA-256…', lambda: installer_hash(path),
                  lambda digest: self.confirm(path, digest))

    def confirm(self, path, digest):
        def setup():
            progress = lambda text, completed=None, total=None: GLib.idle_add(
                self.update_progress, text, completed, total)
            self.task('Preparing setup…', lambda: install(path, digest, progress), lambda _: None,
                      show_spinner=False)

        mismatch = digest != TESTED_SHA256
        if not mismatch and not self.state:
            setup()
            return
        body = ''
        if mismatch:
            body = (f'The SHA-256 does not match {TESTED}. This file may be a different build or '
                    'may have been modified. Only continue if you trust its source.\n\n'
                    f'Selected SHA-256\n{digest}\n\nTested SHA-256\n{TESTED_SHA256}')
        if self.state:
            body += '\n\nYour current game files will be replaced after setup succeeds. Saves are kept separately.'
        alert = Adw.AlertDialog(heading='Untested installer' if mismatch else 'Replace game files?',
                                body=body.strip())
        alert.add_response('cancel', 'Cancel')
        alert.add_response('install', 'Install Anyway' if mismatch else 'Replace')
        alert.set_default_response('cancel')
        alert.set_close_response('cancel')
        alert.set_response_appearance('install', Adw.ResponseAppearance.DESTRUCTIVE)
        alert.connect('response', lambda _, choice: setup() if choice == 'install' else None)
        alert.present(self.window)

    def check_clicked(self, _button):
        def display(tag):
            if not tag:
                self.message.set_label('No newer launcher release found.')
                return
            alert = Adw.AlertDialog(heading='Launcher update available',
                                    body=f'You have {LAUNCHER_VERSION}. Version {tag} is available.')
            url = f'https://github.com/{LAUNCHER_REPO}/releases/tag/{tag}'
            alert.set_extra_child(Gtk.LinkButton(label='View release on GitHub', uri=url))
            alert.add_response('close', 'Close')
            alert.set_close_response('close')
            alert.present(self.window)
        self.task('Checking for launcher updates…', check_launcher_updates, display)


if __name__ == '__main__':
    GLib.set_application_name('Gardendless Launcher')
    raise SystemExit(Launcher().run())
