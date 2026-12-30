// Behaviour of the shared components (components/). Every page of the application carries this
// script, so a component works anywhere. It is bundled by `make assets` into paive.min.js, after
// htmx. Each module installs its document-level listeners, in the order below, which is the order
// they are registered in - several listen to the same htmx event, and the shared "afterReset" list
// of forms.js is filled in this order.
import { install as installBusy } from "./busy.js";
import { install as installCalendar } from "./calendar.js";
import { install as installCharts } from "./charts.js";
import { install as installChat } from "./chat.js";
import { install as installCheckboxSet } from "./checkbox_set.js";
import { install as installCombobox } from "./combobox.js";
import { install as installCopy } from "./copy.js";
import { install as installCounter } from "./counter.js";
import { install as installDefaults } from "./defaults.js";
import { install as installDialogs } from "./dialogs.js";
import { install as installDownload } from "./download.js";
import { install as installDropZone } from "./drop_zone.js";
import { install as installEditing } from "./editing.js";
import { install as installEdits } from "./edits.js";
import { install as installErrorSummary } from "./error_summary.js";
import { install as installFilters } from "./filters.js";
import { install as installFocus } from "./focus.js";
import { install as installForms } from "./forms.js";
import { install as installGraph } from "./graph.js";
import { install as installJsonEditor } from "./json_editor.js";
import { install as installKeepOpen } from "./keep_open.js";
import { install as installLoadMore } from "./load_more.js";
import { install as installMarkdownEditor } from "./markdown_editor.js";
import { install as installMenus } from "./menus.js";
import { install as installPartials } from "./partials.js";
import { install as installPassword } from "./password.js";
import { install as installPopovers } from "./popovers.js";
import { install as installReady } from "./ready.js";
import { install as installSearch } from "./search.js";
import { install as installSelection } from "./selection.js";
import { install as installSide } from "./side.js";
import { install as installSlider } from "./slider.js";
import { install as installTabs } from "./tabs.js";
import { install as installTimeline } from "./timeline.js";
import { install as installToastLayer } from "./toast_layer.js";
import { install as installToasts } from "./toasts.js";
import { install as installTooltip } from "./tooltip.js";
import { install as installTransitions } from "./transitions.js";
import { install as installTransport } from "./transport.js";
import { install as installUnsaved } from "./unsaved.js";
import { install as installValueList } from "./value_list.js";

installReady();
installBusy();
installPartials();
installDialogs();
installForms();
// before installSelection(): the focus module focuses a clicked control in a capture listener which
// has to run before the one of the selection module, which stops the click of an aria-disabled one
installFocus();
// after the focus module, which gives the focus to what asks for it in new content: an open calendar
// takes it back. Before the popovers module, which leaves a refused opening alone
installCalendar();
// after the focus module, which records where the focus was in its own "htmx:before:swap" before
// an element which leaves is made inert by this one
installTransitions();
installToasts();
installToastLayer();
installTabs();
installMenus();
installLoadMore();
// after the load more module, which puts the focus on the first item a swap brought before the
// timeline module puts a day heading in front of it - the focus lands on an entry, not a heading
installTimeline();
installSelection();
installSearch();
installCombobox();
installFilters();
installSlider();
installCounter();
installEdits();
installErrorSummary();
installJsonEditor();
installMarkdownEditor();
installTransport();
installDropZone();
installValueList();
installCheckboxSet();
// after the combobox module, which changes the ids of the controls it takes over, and before the
// unsaved module, which counts what differs from the defaults
installDefaults();
installUnsaved();
installChat();
installEditing();
installCopy();
installPassword();
installDownload();
installPopovers();
installSide();
installTooltip();
// after the tooltip module: both take Escape in the capture phase, each only when a tip of its own
// was shown
installCharts();
installGraph();
installKeepOpen();
