# the names the client script reads, in one place which imports nothing of paive: the components
# and the pages write them into the markup, ``client/hooks.js`` - generated from this module and
# from ``_events.py`` by ``tools/client_hooks.py`` (``make assets``) - holds the same names for the
# modules of ``client/``, so none of them is written twice. The events are in ``_events.py``.
#
# A name of a ``data-`` attribute is given without its prefix: the markup takes it as the key of
# ``data=``, the script writes ``data-${NAME}``. The names which components export (``COMBOBOX``,
# ``TOAST``, ...) are exported from ``components`` as before; the others are private to the
# package. A name is a plain string constant: the generator writes every upper case name of this
# module, in the order of the module

from typing import Final

# the data attribute which tells the client script what to mark busy in place of the target
BUSY: Final = "busy"

# the attributes which mark the log of a chat, kept at the bottom while it grows, and the composer
# whose text area sends on Enter
CHAT_LOG: Final = "chat-log"
CHAT_COMPOSER: Final = "chat-composer"
# marks an outgoing message: the client script tells the reader's own message from a reply by it,
# when the stream which placed it broke off
CHAT_OWN: Final = "chat-own"
# marks a chat item which is still being produced (aria-busy says it to assistive technology)
CHAT_PENDING: Final = "chat-pending"
# the parts of a pending item which the client script ends when the stream which placed it ends
# with the item still pending: ``-line`` marks the pending line it removes, ``-end`` the hidden
# texts it may show, by their value - ``stopped`` (the Stop button of the composer ended the
# stream) or ``interrupted`` (it ended otherwise)
CHAT_PENDING_LINE: Final = "chat-pending-line"
CHAT_END: Final = "chat-end"
CHAT_STOPPED: Final = "stopped"
CHAT_INTERRUPTED: Final = "interrupted"
# the Stop button of a composer, and the attribute the client script writes on the element holding
# it and Send while the answer of the composer streams: ``streaming``, or ``stopped`` once Stop was
# pressed. Its style shows Stop and hides Send by it
CHAT_STOP: Final = "chat-stop"
CHAT_STREAM: Final = "chat-stream"
CHAT_STREAMING: Final = "streaming"
# marks a chat step which waits for the reader to approve or reject it: it is written open, so the
# client script keeps no open state of the reader for it, and gives the focus to the summary of the
# step which replaced it once Approve or Reject was pressed
CHAT_APPROVAL: Final = "chat-approval"
# the Retry button of a message, whose value is the id of the message: the client script gives the
# focus to the message of that id which replaced it once its answer came, as the button goes with
# the message
CHAT_RETRY: Final = "chat-retry"
# the attribute the client script writes on the form of a composer while its text area holds a text
# which is not blank, or it holds files to send: Send has the primary look, and the keys are told
# under the field in place of the hint
CHAT_FILLED: Final = "chat-filled"
# the attribute of the form of a composer whose value is what its error says of a send which got
# no answer at all (the connection failed)
CHAT_NOT_SENT: Final = "chat-not-sent"
# likewise, of a send whose answer began and broke off, so the server may have taken the message -
# of a stream, before anything but the reader's own message was placed
CHAT_NOT_RECEIVED: Final = "chat-not-received"
# the first item of a log, which loads the earlier messages once it is scrolled into view: the log
# is marked busy meanwhile, and the reader keeps their place in it
CHAT_EARLIER: Final = "chat-earlier"
# its value once a load failed, which the client script writes and takes away as the next one
# begins: the item says so in place of the words of the load
CHAT_EARLIER_FAILED: Final = "failed"
# the button of a log which tells of the messages which arrived while the reader was scrolled up
# and goes to its end: its value is the template of its text (``{count}``), ``-count`` the number
# of those messages, which the client script writes, and the button is hidden while there is none
CHAT_NEW: Final = "chat-new"
CHAT_NEW_COUNT: Final = f"{CHAT_NEW}-count"
# the attribute the client script writes on a log while a smooth scroll to its end is on its way:
# the moment (of ``performance.now()``) by which it is done. Until then the log counts as at its
# end, so a message which arrives meanwhile is followed too
CHAT_ARRIVING: Final = "chat-arriving"

# the attribute of the wrapper of the drawing of a chart (the client script makes it a stop of the
# focus, described by its hidden child, the words of the keys), whose values the client script shows
# in a tip on hover and on the arrow keys; its value is the kind - ``marks`` (bars and slices, each
# marked by ``-mark``, whose value is the row of the data table it stands for), ``rows`` (the same
# of horizontal bars, whose tip stands beside them) or ``lines`` (the points of the polylines, under
# the crosshair ``-cross``: its first child is the line, then a marker for each polyline in their
# order). The script writes ``-active`` on the mark it shows, and
# on the crosshair, with the index of the point. The tip (``-tip``) has a ``-head`` for the first
# cell of the row and a ``-value`` for each other cell, in their order, and one more for the
# ``-share`` of a mark, which the table has no cell for; ``-status`` is the polite
# live region the script says the values in (its value counts the turns, so only the last is said).
# On the wrapper it writes ``-leaving`` while the tip waits to hide after the pointer left the mark,
# and ``-dismissed``, with the index, after Escape hid the tip of a mark or a point
CHART: Final = "chart"
CHART_MARKS: Final = "marks"
CHART_ROWS: Final = "rows"
CHART_LINES: Final = "lines"
CHART_MARK: Final = f"{CHART}-mark"
CHART_CROSS: Final = f"{CHART}-cross"
CHART_ACTIVE: Final = f"{CHART}-active"
CHART_TIP: Final = f"{CHART}-tip"
CHART_HEAD: Final = f"{CHART}-head"
CHART_VALUE: Final = f"{CHART}-value"
CHART_SHARE: Final = f"{CHART}-share"
CHART_STATUS: Final = f"{CHART}-status"
CHART_LEAVING: Final = f"{CHART}-leaving"
CHART_DISMISSED: Final = f"{CHART}-dismissed"

# the attribute of the fieldset of a ``checkbox_set``, whose options the client script keeps in step
# with its head box (``-all``, which checks or clears them all and shows whether all, some or none
# are checked) and its count (``-count``, whose value is the template of the count, with
# ``{checked}`` and ``{total}``)
CHECKBOX_SET: Final = "checkbox-set"
CHECKBOX_SET_ALL: Final = f"{CHECKBOX_SET}-all"
CHECKBOX_SET_COUNT: Final = f"{CHECKBOX_SET}-count"

# the attribute of the wrapper of a combobox or a multi-select, which the client script enhances;
# its value is the kind - ``select`` (a ``select`` and the widget which stands for it),
# ``multiple`` (the same, of a ``select multiple``) or ``input`` (a text input of a ``datalist``).
# The other attributes are named after it: ``-custom``, ``-empty``, ``-added``, ``-removed`` on the
# wrapper (the texts the script writes and whether any text is a choice) and ``-part`` on the
# parts, ``-label`` on the text input of ``input``, which holds the label of its value. ``-added``
# also marks an option the script made of a typed text
COMBOBOX: Final = "combobox"
COMBOBOX_PART: Final = f"{COMBOBOX}-part"
COMBOBOX_EMPTY: Final = f"{COMBOBOX}-empty"
COMBOBOX_CUSTOM: Final = f"{COMBOBOX}-custom"
COMBOBOX_ADDED: Final = f"{COMBOBOX}-added"
COMBOBOX_REMOVED: Final = f"{COMBOBOX}-removed"
COMBOBOX_LABEL: Final = f"{COMBOBOX}-label"
# the values of ``COMBOBOX_PART``, the parts of the widget
COMBOBOX_WIDGET: Final = "widget"
COMBOBOX_INPUT: Final = "input"
COMBOBOX_LIST: Final = "list"
COMBOBOX_STATUS: Final = "status"
COMBOBOX_CHIPS: Final = "chips"
COMBOBOX_CHIP: Final = "chip"
COMBOBOX_CHIP_TEXT: Final = "chip-text"
COMBOBOX_REMOVE: Final = "remove"
COMBOBOX_NATIVE: Final = "native"
COMBOBOX_VALUE: Final = "value"
# the values of ``COMBOBOX``, the kinds of control; the option of a list carries its value in
# ``OPTION_VALUE`` (the chip of a chosen one as well)
COMBOBOX_SELECT: Final = "select"
COMBOBOX_MULTIPLE: Final = "multiple"
COMBOBOX_INPUT_KIND: Final = "input"
OPTION_VALUE: Final = "value"
# the option of the list the keys have reached, and the option which tells the list is empty (its
# value says whether the endpoint or the script wrote it)
OPTION_ACTIVE: Final = "active"
OPTION_EMPTY: Final = "empty"
# the attribute of the wrapper of a ``filter_button``: a ``select`` which owns the value and lies
# over what is drawn, the text of its chosen option in the element with ``-value``, which the client
# script keeps in step, and the button which clears it with ``-clear``
FILTER_BUTTON: Final = "filter-button"
FILTER_BUTTON_VALUE: Final = f"{FILTER_BUTTON}-value"
FILTER_BUTTON_CLEAR: Final = f"{FILTER_BUTTON}-clear"
# the attribute of the button of ``filters`` which clears every ``filter_button`` in it
FILTERS_CLEAR: Final = "filters-clear"
# the attribute of the form of ``filters``, whose requests send a date without its time, or a time
# without its date, as none
FILTERS: Final = "filters"
# the query parameter which carries what was typed to the endpoint of ``Suggestions``
QUERY_PARAM: Final = "query"

# the key of the detail of the ``pv:download`` event (``DOWNLOAD`` of ``_events.py``) which holds
# the address of the file to save - not a ``data-`` attribute
DOWNLOAD_URL: Final = "url"
# the key of that detail which says the file is of another origin - the server decided it when it
# checked the address against ``DownloadSources``, and the script saves such a file through a frame
DOWNLOAD_FOREIGN: Final = "foreign"
# the attribute which marks the link of a ``download_button`` to another origin (one it checked
# against ``DownloadSources``): the client script saves the file of such a link through a hidden
# frame, and leaves every other link as it is
DOWNLOAD_FRAME: Final = "download-frame"
# the attribute which marks the ``template`` inside a ``toast_region`` which holds the toast the
# client script shows when a file of another origin could not be saved: the toast is written in
# Python, with its styles and its words, and the script only copies it into the region
DOWNLOAD_FAILED: Final = "download-failed"

# the attribute which marks the copy button of a ``code_block``; its value is what is announced
# once the text was copied
COPY_CODE: Final = "copy-code"

# the attribute which marks a ``copy_button``; its value is what is announced once the text was
# copied. The text comes from ``COPY_TEXT`` (the text itself) or ``COPY_FROM`` (the id of the
# element whose text content it is)
COPY: Final = "copy"
COPY_TEXT: Final = "copy-text"
COPY_FROM: Final = "copy-from"

# the attribute which marks the button of a ``password_field`` which reveals what was typed, which
# the client script shows and toggles; its value is the tooltip of the button while the text is
# revealed. ``base.css`` hides the reveal button of Edge by it
PASSWORD_REVEAL: Final = "password-reveal"

# the attribute which marks the panel of the calendar of a ``date_field``; its value is the id of
# the field. The panel carries what the client script draws the days of a month from: the day it is
# today (``-today``), the names of the months (``-months``, a JSON array), the template of the
# heading (``-heading``) and the first day of a week (``-week-start``, 0 for Sunday to 6). A button
# of its head moves the shown month by the value of ``-step``, in months. The script writes the day
# of each cell (``-day``), marks the days of the months beside the shown one (``-outside``), and
# marks the panel (``-from-field``) when it was opened by a key in the field, not by its button
CALENDAR: Final = "calendar"
CALENDAR_TODAY: Final = f"{CALENDAR}-today"
CALENDAR_MONTHS: Final = f"{CALENDAR}-months"
CALENDAR_HEADING: Final = f"{CALENDAR}-heading"
CALENDAR_WEEK_START: Final = f"{CALENDAR}-week-start"
CALENDAR_STEP: Final = f"{CALENDAR}-step"
CALENDAR_DAY: Final = f"{CALENDAR}-day"
CALENDAR_OUTSIDE: Final = f"{CALENDAR}-outside"
CALENDAR_FROM_FIELD: Final = f"{CALENDAR}-from-field"

# the attribute which marks the button of an ``open_dialog`` that loads: the client script puts the
# first content back in the body of the dialog when the request starts
DIALOG_LOAD: Final = "dialog-load"
# the attribute which marks a dialog an answer opened (``update(Open(...))``): the client script
# shows it once it is placed, and takes it out of the page once it is closed
DIALOG_OPENED: Final = "dialog-opened"
# the key of the detail of the ``pv:dialog-close`` event (``DIALOG_CLOSE`` of ``_events.py``) which
# holds the ids of the dialogs to close - not a ``data-`` attribute
DIALOG_CLOSE_IDS: Final = "ids"

# the attribute which marks the wrapper of a ``drop_zone`` and prefixes the others it carries
# (``-accept``, ``-max-size``, ``-max-files`` and the texts of the messages) and the parts the
# client script works with (``-part``); the wrapper carries ``-dragging`` while files are dragged
# over it, and ``-uploading`` while a request which sends its files is in flight. A wrapper with
# ``-added`` (the text which tells of files added, the composer of a chat) says it in its part
# ``status`` when files are added other than by the dialog of the input. The size of a file is
# written by what the wrapper carries too: the steps of a kilobyte and a megabyte, the words of each
# unit and the marks of a number, the one rule of a size the server writes
DROP_ZONE: Final = "drop-zone"
DROP_ZONE_PART: Final = f"{DROP_ZONE}-part"
DROP_ZONE_ACCEPT: Final = f"{DROP_ZONE}-accept"
DROP_ZONE_MAX_SIZE: Final = f"{DROP_ZONE}-max-size"
DROP_ZONE_MAX_FILES: Final = f"{DROP_ZONE}-max-files"
DROP_ZONE_WRONG_TYPE: Final = f"{DROP_ZONE}-wrong-type"
DROP_ZONE_TOO_LARGE: Final = f"{DROP_ZONE}-too-large"
DROP_ZONE_TOO_MANY: Final = f"{DROP_ZONE}-too-many"
DROP_ZONE_ADDED: Final = f"{DROP_ZONE}-added"
# what a ``drop_zone`` says of its upload in the error of its input: files cannot be added
# meanwhile, it ended without an answer, or its answer broke off. A zone without them (the composer
# of a chat, which disables its input and has a report of its own) says none of them
DROP_ZONE_BUSY: Final = f"{DROP_ZONE}-busy"
DROP_ZONE_NOT_SENT: Final = f"{DROP_ZONE}-not-sent"
DROP_ZONE_NOT_RECEIVED: Final = f"{DROP_ZONE}-not-received"
# the short word a refused file shows in place of its reason, by the cause, where the zone gives
# one (the chips of a chat composer): the reason is said in full in the error of the input
DROP_ZONE_WRONG_TYPE_WORD: Final = f"{DROP_ZONE}-wrong-type-word"
DROP_ZONE_TOO_LARGE_WORD: Final = f"{DROP_ZONE}-too-large-word"
DROP_ZONE_TOO_MANY_WORD: Final = f"{DROP_ZONE}-too-many-word"
DROP_ZONE_KILOBYTE: Final = f"{DROP_ZONE}-kilobyte"
DROP_ZONE_MEGABYTE: Final = f"{DROP_ZONE}-megabyte"
DROP_ZONE_BYTES_TEXT: Final = f"{DROP_ZONE}-bytes-text"
DROP_ZONE_KILOBYTES_TEXT: Final = f"{DROP_ZONE}-kilobytes-text"
DROP_ZONE_MEGABYTES_TEXT: Final = f"{DROP_ZONE}-megabytes-text"
DROP_ZONE_DECIMAL_MARK: Final = f"{DROP_ZONE}-decimal-mark"
DROP_ZONE_GROUP_MARK: Final = f"{DROP_ZONE}-group-mark"
DROP_ZONE_DRAGGING: Final = "dragging"
# on the wrapper while its files are sent: empty while it is not known how much of the request was
# sent, else one of the two values - a part, whose share (0 to 1) is the custom property, or all of
# it, with no answer yet
DROP_ZONE_UPLOADING: Final = f"{DROP_ZONE}-uploading"
DROP_ZONE_SENDING: Final = "sending"
DROP_ZONE_PROCESSING: Final = "processing"
DROP_ZONE_SHARE: Final = "--drop-zone-share"
# the values of ``DROP_ZONE_PART``: the list of the files held and the template of its items, and
# the list of the files refused and the template of its items (a zone without them lists none)
DROP_ZONE_LIST: Final = "list"
DROP_ZONE_ITEM: Final = "item"
DROP_ZONE_REFUSED: Final = "refused"
DROP_ZONE_REFUSED_ITEM: Final = "refused-item"
# the parts of an item: the name and the size of a file, why it was refused, and its buttons
DROP_ZONE_NAME: Final = "name"
DROP_ZONE_SIZE: Final = "size"
DROP_ZONE_REASON: Final = "reason"
DROP_ZONE_REMOVE: Final = "remove"
DROP_ZONE_CANCEL: Final = "cancel"
DROP_ZONE_DISMISS: Final = "dismiss"
DROP_ZONE_STATUS: Final = "status"
# the part the client script writes in the error of the input: what is said of the upload
DROP_ZONE_NOTICE: Final = "notice"

# the attribute which marks an edit form; the client script activates the button marked by
# ``EDIT_CANCEL`` on Escape in it
EDIT_FORM: Final = "edit-form"
EDIT_CANCEL: Final = "edit-cancel"

# the attribute which marks a form to be cleared once its request succeeded
FORM_RESET: Final = "reset-on-success"

# the key of the hidden input which ``ui.checkbox_group`` and ``ui.value_list`` write beside their
# controls, its value the name of the list: a form sends it whether or not any row or box is, so
# ``bind_form`` reads a list it names which sent no value as empty, not as absent. A form key, not
# a ``data-`` attribute: the client script does not read it
LISTS: Final = "pv-lists"

# the attribute of an error summary; the client script moves the focus to the control of a clicked
# error (a summary asks for the focus by its ``autofocus``, which the script honours in a swap)
ERROR_SUMMARY: Final = "error-summary"

# the attribute the client script puts, in content which is swapped in, on an element which had
# ``autofocus``: the native attribute is taken off there, as the browser would focus the element
# when it is inserted, and htmx would focus it again after it settled - the script focuses it once
AUTOFOCUS: Final = "autofocus"

# the suffix of the id of the error of a control: ``<control id>-error``. The error summary and the
# client script (the chat composer, the drop zone, the JSON editor) find the element by it
ERROR_SUFFIX: Final = "-error"
# what the id of a control is given to name the whole field, which a live validation answers with
FIELD_SUFFIX: Final = "-field"
# the suffix of the id of the hint of a control: ``<control id>-hint``. An error replaces the hint,
# and the drop zone hides it by this id while its script shows one
HINT_SUFFIX: Final = "-hint"

# the attribute which marks the root of a ``graph``, the one the client script draws the links of;
# its value is the direction. The nodes carry their key as ``-node``, the waypoints of the long
# links (empty spans which take room in a rank) their id as ``-waypoint``. The hidden list of the
# links of a node is read for the drawing: an item holds the key of the node the link leads to as
# ``-link``, the ids of the waypoints it passes (a space between them) as ``-via``, and its tone
# and line as ``-tone`` and ``-line``; the label of the link is the part marked ``-link-label``.
# The empty ``svg`` of the root is marked ``-layer``. The script writes into it the ``-path`` of
# each link, its ``-head`` (the arrowhead) and ``-text`` (the label), each with the keys of the
# nodes it joins as ``-from`` and ``-to`` and the tone and line of the link; and it marks the root
# ``-focus`` while a node is hovered or has the focus, and the node, its neighbours and the links
# which touch it ``-near``, and the rest of its own nodes and drawn parts ``-far``. The value of
# the root is ``GRAPH_DOWN`` or ``GRAPH_RIGHT``, the two directions of ``GraphDirection``. The
# root holds the ``-view`` (the element which scrolls and takes the focus), which holds the
# ``-layer`` and the ``-canvas`` (the ranks). A root with a viewport has the zoom steps it offers
# (percentages, a space between them) as ``-steps`` and, before the ``-view``, the ``-tools``: the
# buttons ``-zoom-in``, ``-zoom-out`` and ``-fit`` and the ``-level`` text. The script writes the
# percentage the canvas is shown at as ``-zoom`` on the root, and into the ``-level``. The button of
# the title of a node with an action is marked ``-select``: a click elsewhere in the node goes to it
GRAPH: Final = "graph"
GRAPH_DOWN: Final = "down"
GRAPH_RIGHT: Final = "right"
GRAPH_LAYER: Final = f"{GRAPH}-layer"
GRAPH_VIEW: Final = f"{GRAPH}-view"
GRAPH_CANVAS: Final = f"{GRAPH}-canvas"
GRAPH_STEPS: Final = f"{GRAPH}-steps"
GRAPH_ZOOM: Final = f"{GRAPH}-zoom"
# the step of the zoom which shows a graph at its own size, in percent: a fit never goes beyond it
GRAPH_FULL: Final = "100"
GRAPH_TOOLS: Final = f"{GRAPH}-tools"
GRAPH_ZOOM_IN: Final = f"{GRAPH}-zoom-in"
GRAPH_ZOOM_OUT: Final = f"{GRAPH}-zoom-out"
GRAPH_FIT: Final = f"{GRAPH}-fit"
GRAPH_LEVEL: Final = f"{GRAPH}-level"
GRAPH_NODE: Final = f"{GRAPH}-node"
GRAPH_WAYPOINT: Final = f"{GRAPH}-waypoint"
GRAPH_LINK: Final = f"{GRAPH}-link"
GRAPH_VIA: Final = f"{GRAPH}-via"
GRAPH_TONE: Final = f"{GRAPH}-tone"
GRAPH_LINE: Final = f"{GRAPH}-line"
GRAPH_LINK_LABEL: Final = f"{GRAPH}-link-label"
GRAPH_PATH: Final = f"{GRAPH}-path"
GRAPH_HEAD: Final = f"{GRAPH}-head"
GRAPH_TEXT: Final = f"{GRAPH}-text"
GRAPH_FROM: Final = f"{GRAPH}-from"
GRAPH_TO: Final = f"{GRAPH}-to"
GRAPH_FOCUS: Final = f"{GRAPH}-focus"
GRAPH_NEAR: Final = f"{GRAPH}-near"
GRAPH_FAR: Final = f"{GRAPH}-far"
GRAPH_SELECT: Final = f"{GRAPH}-select"

# the attributes of the JSON editor: on the text area, the id of the element its message is written
# to; on the message, the text of it with ``{reason}``; on the Format button, the id of the area
JSON_EDITOR: Final = "json-editor"
JSON_INVALID: Final = "json-invalid"
JSON_FORMAT: Final = "json-format"

# the attributes of the toolbar of the Markdown editor: on the toolbar, the id of the text area its
# buttons edit (written hidden, the client script shows it); on each button, the action it does -
# one of the values below
MARKDOWN_EDITOR: Final = "markdown-editor"
MARKDOWN_ACTION: Final = "markdown-action"
MARKDOWN_BOLD: Final = "bold"
MARKDOWN_ITALIC: Final = "italic"
MARKDOWN_LINK: Final = "link"
MARKDOWN_LIST: Final = "list"
MARKDOWN_CODE: Final = "code"

# the attribute of an element which is morphed again and again (a live ``waterfall``): a
# ``details`` in it which the reader opened stays open when a morph brings it closed - the client
# script cancels the removal of its ``open``
KEEP_OPEN: Final = "keep-open"

# the attribute which marks the button of ``load_more``, the one the client script moves the focus
# on from, to the first item loaded
LOAD_MORE: Final = "load-more"

# the attribute which marks the popover of ``menu``; its value is where the menu is placed, for the
# browsers without CSS anchor positioning
MENU: Final = "menu"

# the attributes which base.css styles on the page itself: the skip link, the button which opens the
# side column under 900px, and the side column of a page, a popover of its own
PAGE_SKIP_LINK: Final = "skip-link"
PAGE_MENU: Final = "page-menu"
PAGE_SIDE: Final = "page-side"
# the width under which the side column is the drawer and above which it is a column, which
# collapses (``components._base.MEDIUM`` is this one, so base.css and the components share it): the
# client script reads it to know when the collapsed column clips
SIDE_DRAWER: Final = "(max-width: 899.98px)"
# the collapse of the side column from 900px (``PageSide(collapse=...)``): the button at its top
# which collapses and expands it, the attribute the client script puts on the side while it is
# collapsed, and the key of the browser's local storage which keeps that across pages (``1`` while
# collapsed, absent otherwise). A part of the button carries ``-when``, the state it is shown in:
# ``expanded`` or ``collapsed``. The one tip of the side, a manual popover, says the label of the
# item under the pointer or the focus while the side is collapsed. The script marks a side
# ``-toggled`` once its button is pressed: only then does the column move, never as a page applies
# the stored state
PAGE_SIDE_TOGGLE: Final = "page-side-toggle"
PAGE_SIDE_COLLAPSED: Final = "page-side-collapsed"
PAGE_SIDE_TOGGLED: Final = "page-side-toggled"
PAGE_SIDE_STORED: Final = "paive:page-side-collapsed"
PAGE_SIDE_WHEN: Final = "page-side-when"
PAGE_SIDE_EXPANDED_PART: Final = "expanded"
PAGE_SIDE_COLLAPSED_PART: Final = "collapsed"
PAGE_SIDE_TIP: Final = "page-side-tip"
# what the client script makes inert while the side is collapsed from 900px (what the narrow column
# clips: anything which is no item, no title of a group and not the tip, and what follows the label
# in an item) carries this attribute too, so that it lifts only the inert it set, never one of the
# application or of a fade
PAGE_SIDE_CLIPPED: Final = "page-side-clipped"
# what a collapsed side shows of an item (a link of ``nav_list``, a ``list_row``, the button which
# collapses the side): the item marked ``SIDE_ITEM`` keeps what comes before its ``SIDE_LABEL`` (an
# icon, a leading avatar) and hides the label and all after it; the text of the label is what the
# tip of the side says. The title of a group of ``nav_list`` is marked ``SIDE_TITLE`` and is a
# divider while the side is collapsed
SIDE_ITEM: Final = "side-item"
SIDE_LABEL: Final = "side-label"
SIDE_TITLE: Final = "side-title"

# the attribute which marks the panel of a ``popover``; its value is where the panel is placed, for
# the browsers without CSS anchor positioning, as for ``MENU``
POPOVER: Final = "popover"

# the attribute of a region which scrolls sideways and shows a fade at an edge with more content
# beyond it; base.css holds the rules (the markup library has no ``@property`` or ``@keyframes``)
SCROLL_CUE: Final = "scroll-cue"

# the attribute of the form of a live search; the client script drops a request which repeats the
# query of one before it
SEARCH: Final = "live-search"

# the attribute of the parts of a table's row selection. On the ``bulk_actions`` form its value is
# the text of the count (with ``{count}``); on an input it is the part it plays - ``row`` (the
# checkbox of a row), ``all`` (the select-all checkbox), ``kept`` (a hidden input of a selected key
# whose row is not shown); on the clear button it is ``clear``. The form also carries the scope in
# ``SELECTION_SCOPE``; ``SELECTION_RESTORED`` marks a ``kept`` input which the script wrote
SELECTION: Final = "selection"
SELECTION_SCOPE: Final = "selection-scope"
SELECTION_RESTORED: Final = "selection-restored"
SELECTION_ROW: Final = "row"
SELECTION_ALL: Final = "all"
SELECTION_KEPT: Final = "kept"
SELECTION_CLEAR: Final = "clear"

# the attribute of a text control whose characters are counted: the id of its counter. The counter
# carries the most characters (``-limit``), the templates the client script fills - its text
# (``-text``, ``{count}`` and ``{limit}``) and what is said as the limit nears (``-left``) and is
# passed (``-over``, ``{count}``) -, the mark between the thousands (``-mark``) and, while the text
# is too long, ``-passed``. The element after it is the polite live region (``-status``)
COUNTER: Final = "counter"
COUNTER_LIMIT: Final = f"{COUNTER}-limit"
COUNTER_TEXT: Final = f"{COUNTER}-text"
COUNTER_LEFT: Final = f"{COUNTER}-left"
COUNTER_OVER: Final = f"{COUNTER}-over"
COUNTER_MARK: Final = f"{COUNTER}-mark"
COUNTER_PASSED: Final = f"{COUNTER}-passed"
COUNTER_STATUS: Final = f"{COUNTER}-status"

# the attribute which marks a range input to show its value in the ``output`` of the id it holds
SLIDER_OUTPUT: Final = "slider-output"

# the attribute which marks the tablist of ``tabs``
TABS: Final = "tabs"
# the attribute which repeats a tab's label for the hidden bold copy of it, drawn by the style of a
# tab (``attr(data-label)``); the script does not read it
TAB_LABEL: Final = "label"

# the attribute which marks the list of ``timeline``, the one the client script keeps the day
# headings of, and announces the live entries of; its entries carry their day (``-day``, and
# ``-day-label`` for the heading), the headings ``-day-heading`` (the day) and the list the level of
# the headings it holds (``-heading-level``); the title of an entry and the hidden status beside
# the list are marked ``-title`` and ``-status``
TIMELINE: Final = "timeline"
TIMELINE_DAY: Final = "day"
TIMELINE_DAY_LABEL: Final = "day-label"
TIMELINE_DAY_HEADING: Final = "day-heading"
TIMELINE_HEADING_LEVEL: Final = "heading-level"
TIMELINE_TITLE: Final = f"{TIMELINE}-title"
TIMELINE_STATUS: Final = f"{TIMELINE}-status"

# the attribute which marks every toast - the element the client script finds from its dismiss
# button and removes once its fade ended. Its value is the duration of the fade in milliseconds for
# a toast which fades, empty for one which stays. The roles say how a toast is announced, not what
# it is: a status toast has none. ``TOAST_DISMISS`` marks the button dismissing a toast;
# ``TOAST_REGION`` the container of every toast (found by the client script from a toast) and
# ``TOAST_STATUSES`` its polite child, which holds the status toasts
TOAST: Final = "toast"
TOAST_DISMISS: Final = "dismiss-toast"
TOAST_REGION: Final = "toast-region"
TOAST_STATUSES: Final = "toast-statuses"
# marks a toast whose fade waited (under the pointer) as the client script moved it into or out of a
# modal dialog: its style holds the fade until the pointer moves, which tells what is under it
TOAST_HELD: Final = "toast-held"

# the attribute which marks the wrapper of a ``tooltip``; its value is the side of the wrapper the
# tip is placed on. The tip is a manual popover which the client script shows, places and hides
TOOLTIP: Final = "tooltip"
# the values of ``TOOLTIP``, the side of the wrapper the tip is placed on
TOOLTIP_TOP: Final = "top"
TOOLTIP_BOTTOM: Final = "bottom"

# the attribute of an ``unsaved_status``, its value the template of its text (with ``{count}``): the
# client script counts the controls of its form which differ from their defaults, writes the text
# into the ``span`` of the status and shows it while there are any. The form is the one the status
# sits in, or the one of the id in ``-form``. The ``template`` of the status holds the mark of a
# changed choice, ``-changed``, which the script copies into the label of each checkbox and radio
# button which differs from its default, and takes out of it again
UNSAVED: Final = "unsaved"
UNSAVED_FORM: Final = f"{UNSAVED}-form"
UNSAVED_CHANGED: Final = f"{UNSAVED}-changed"

# the attribute of the group of the two inputs of a ``datetime_field``: the client script counts
# them as one change, sends the group ``EDIT_LEFT`` once the reader left both, and brings a link
# of an error summary to the one which is missing
DATETIME: Final = "datetime"

# the attribute which marks the root of a ``value_list``, the one the client script adds rows to and
# removes them from; its value is the label of the list, which the names of the rows are written
# with. Its parts carry ``-part``: the list of ``rows``, each ``row``, the ``remove`` button of a
# row, the ``add`` button and the ``template`` of an empty row, whose input and button hold the
# templates of their names. ``written`` is the template the script keeps the rows the server wrote
# in, which a reset of the form puts back
VALUE_LIST: Final = "value-list"
VALUE_LIST_PART: Final = f"{VALUE_LIST}-part"
VALUE_LIST_ROWS: Final = "rows"
VALUE_LIST_ROW: Final = "row"
VALUE_LIST_REMOVE: Final = "remove"
VALUE_LIST_ADD: Final = "add"
VALUE_LIST_TEMPLATE: Final = "template"
VALUE_LIST_WRITTEN: Final = "written"

# the values of ``MENU`` and ``POPOVER``, the edge of the invoker the panel lines up with
ANCHOR_START: Final = "start"
ANCHOR_END: Final = "end"

# the names of the animations - keyframes of base.css (styles in code cannot hold at-rules), used
# by the styles of the components. This module owns them: ``branding`` imports this one, not the
# other way round, and the client script reads ``TOAST_FADE`` from the file generated from here;
# ``branding`` exports all but ``SLIDE``. ``TOAST_FADE`` is the one a status toast fades by - the
# client script reacts to it only, by the name of its keyframes. ``ENTER`` fades an element in from
# transparent (a toast as it appears), for ``--pv-duration``. ``SPIN`` turns a spinner, ``PULSE``
# pulses the dots of a typing indicator and the blocks of a skeleton, ``SLIDE`` runs the stripe of
# the bar of an upload (``drop_zone``, internal) across it. prefers-reduced-motion leaves them
# running, since a loader which stood still would look stuck: the stripe of an upload runs at half
# speed, and only the blocks of a skeleton do not pulse
TOAST_FADE: Final = "pv-toast-fade"
ENTER: Final = "pv-enter"
SPIN: Final = "pv-spin"
PULSE: Final = "pv-pulse"
SLIDE: Final = "pv-slide"
# the glint of the empty state of a chat log (internal): the star grows past its size and back,
# two small sparks flash beside it; for a time of the motion tokens, so never under reduced motion
GLINT_STAR: Final = "pv-glint-star"
GLINT_SPARK: Final = "pv-glint-spark"
# the wave of the dots of a typing indicator (internal): each dot fades from ``--typing-low`` (30%
# by default, softer under reduced motion) to full and back
TYPING_WAVE: Final = "pv-typing"
# a loader (the ring of a spinner, the bar of an upload and its word): a busy area which holds one
# dims what is around it, not the loader (base.css; a ``progress`` is a loader by its element)
LOADER: Final = "loader"
# an element whose icons point in the direction of reading, back or on (internal): base.css turns
# them around in a right-to-left text
MIRRORED: Final = "mirrored"

# the modifier of ``hx-swap`` which carries the duration a view update fades for, as in
# ``outerHTML pvFade:200ms`` (``htmx.swap(fade=...)``, written by ``update``): what goes in fades
# in, what a ``delete`` takes out fades out and leaves after it. htmx keeps a modifier it does not
# know in the swap it parsed, where the client script reads it. Both fade by the token of
# ``branding.TOKENS`` named here, read from the root of the page
FADE: Final = "pvFade"
EASE: Final = "--pv-ease"
# the start of the fresh id an element a faded ``delete`` takes out gets for the length of its fade
# (a random part follows), so no later answer finds it by its old id and a morph does not reuse it;
# for the reader only: nothing tells a leaving element by it
LEAVING: Final = "pv-leaving-"
