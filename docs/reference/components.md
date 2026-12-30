# `paive.components`

The `ui` namespace of components, and the value types, literal types, constants and shared styles
they use. The components are described by area in [Components](../components.md).

## Values, types and constants

::: paive.components
    options:
      members:
        - CHAT_COMPOSER
        - CHAT_LOG
        - CHAT_PENDING
        - COMBOBOX
        - COPY
        - COPY_CODE
        - COPY_FROM
        - COPY_TEXT
        - DROP_ZONE
        - EDIT_CANCEL
        - EDIT_FORM
        - ERROR_SUMMARY
        - FORM_RESET
        - GRAPH
        - ICON_NAMES
        - JSON_EDITOR
        - JSON_FORMAT
        - JSON_INVALID
        - LIST
        - LOAD_MORE
        - MENU
        - MONO
        - MUTED
        - PAGE_PARAM
        - PANEL
        - POPOVER
        - PROSE
        - QUERY_PARAM
        - SEARCH
        - SELECTION
        - SELECTION_SCOPE
        - SHOW
        - SLIDER_OUTPUT
        - STYLES
        - TABS
        - TIMELINE
        - TOAST
        - TOASTS
        - TOAST_DISMISS
        - TOOLTIP
        - VISUALLY_HIDDEN
        - AccordionItem
        - Action
        - ActionAttributes
        - ActionsAlign
        - Address
        - Align
        - Anchor
        - BulkAction
        - ButtonSize
        - CalendarText
        - ChartPending
        - ChartText
        - ChatApproval
        - ChatAttachment
        - ChatAttachments
        - ChatPending
        - ChatStatus
        - Column
        - ColumnSort
        - Crumb
        - Datum
        - DescribedOption
        - DiffGutter
        - EditMethod
        - Endpoint
        - FieldMessage
        - FieldText
        - FormErrors
        - FormMethod
        - Collapse
        - Gap
        - GraphDirection
        - GraphLine
        - GraphLink
        - GraphNode
        - Handler
        - Heading
        - HeadingSize
        - IconName
        - ImageFit
        - ImageRatio
        - InputMode
        - Justify
        - Layout
        - LayoutElement
        - LazyTab
        - MenuAction
        - MenuLink
        - MenuVariant
        - Method
        - NavItem
        - NavSection
        - NavTab
        - Option
        - OptionGroup
        - Orientation
        - PageWidth
        - Paging
        - Refresh
        - Row
        - Selection
        - SelectionScope
        - Separator
        - Series
        - SheetSide
        - Side
        - Size
        - SortOrder
        - SplitPosition
        - StepState
        - Suggestions
        - Tab
        - Target
        - Term
        - TextTone
        - TextType
        - TextWeight
        - TimelineEntry
        - TitleHeading
        - Tone
        - TooltipPlacement
        - Variant
        - WaterfallRunning
        - WaterfallSpan
        - parse_json_field

## The `ui` namespace

Every component is a function of `ui`: `ui.button(...)`, `ui.card(...)`.

::: paive.components._containers.accordion
    options:
      heading: ui.accordion
      show_root_full_path: false

::: paive.components._text.avatar
    options:
      heading: ui.avatar
      show_root_full_path: false

::: paive.components._text.avatar_group
    options:
      heading: ui.avatar_group
      show_root_full_path: false

::: paive.components._navigation.back_link
    options:
      heading: ui.back_link
      show_root_full_path: false

::: paive.components._feedback.badge
    options:
      heading: ui.badge
      show_root_full_path: false

::: paive.components._charts.bar_chart
    options:
      heading: ui.bar_chart
      show_root_full_path: false

::: paive.components._navigation.breadcrumbs
    options:
      heading: ui.breadcrumbs
      show_root_full_path: false

::: paive.components._buttons.button
    options:
      heading: ui.button
      show_root_full_path: false

::: paive.components._layout.button_group
    options:
      heading: ui.button_group
      show_root_full_path: false

::: paive.components._layout.card
    options:
      heading: ui.card
      show_root_full_path: false

::: paive.components._chat.chat_composer
    options:
      heading: ui.chat_composer
      show_root_full_path: false

::: paive.components._chat.chat_log
    options:
      heading: ui.chat_log
      show_root_full_path: false

::: paive.components._chat.chat_message
    options:
      heading: ui.chat_message
      show_root_full_path: false

::: paive.components._chat.chat_notice
    options:
      heading: ui.chat_notice
      show_root_full_path: false

::: paive.components._chat.chat_step
    options:
      heading: ui.chat_step
      show_root_full_path: false

::: paive.components._chat.chat_stream
    options:
      heading: ui.chat_stream
      show_root_full_path: false

::: paive.components._fields.checkbox
    options:
      heading: ui.checkbox
      show_root_full_path: false

::: paive.components._fields.checkbox_group
    options:
      heading: ui.checkbox_group
      show_root_full_path: false

::: paive.components._fields.checkbox_set
    options:
      heading: ui.checkbox_set
      show_root_full_path: false

::: paive.components._text.code
    options:
      heading: ui.code
      show_root_full_path: false

::: paive.components._data.code_block
    options:
      heading: ui.code_block
      show_root_full_path: false

::: paive.components._layout.columns
    options:
      heading: ui.columns
      show_root_full_path: false

::: paive.components._combobox.combobox
    options:
      heading: ui.combobox
      show_root_full_path: false

::: paive.components._overlays.confirm_dialog
    options:
      heading: ui.confirm_dialog
      show_root_full_path: false

::: paive.components._buttons.copy_button
    options:
      heading: ui.copy_button
      show_root_full_path: false

::: paive.components._fields.date_field
    options:
      heading: ui.date_field
      show_root_full_path: false

::: paive.components._fields.datetime_field
    options:
      heading: ui.datetime_field
      show_root_full_path: false

::: paive.components._overlays.dialog
    options:
      heading: ui.dialog
      show_root_full_path: false

::: paive.components._overlays.dialog_body
    options:
      heading: ui.dialog_body
      show_root_full_path: false

::: paive.components._containers.disclosure
    options:
      heading: ui.disclosure
      show_root_full_path: false

::: paive.components._text.divider
    options:
      heading: ui.divider
      show_root_full_path: false

::: paive.components._charts.donut_chart
    options:
      heading: ui.donut_chart
      show_root_full_path: false

::: paive.components._drop_zone.drop_zone
    options:
      heading: ui.drop_zone
      show_root_full_path: false

::: paive.components._editing.edit_form
    options:
      heading: ui.edit_form
      show_root_full_path: false

::: paive.components._editing.editable
    options:
      heading: ui.editable
      show_root_full_path: false

::: paive.components._feedback.empty_state
    options:
      heading: ui.empty_state
      show_root_full_path: false

::: paive.components._forms.error_summary
    options:
      heading: ui.error_summary
      show_root_full_path: false

::: paive.components._fields.field
    options:
      heading: ui.field
      show_root_full_path: false

::: paive.components._fields.field_target
    options:
      heading: ui.field_target
      show_root_full_path: false

::: paive.components._forms.fieldset
    options:
      heading: ui.fieldset
      show_root_full_path: false

::: paive.components._fields.file_field
    options:
      heading: ui.file_field
      show_root_full_path: false

::: paive.components._forms.filter_button
    options:
      heading: ui.filter_button
      show_root_full_path: false

::: paive.components._forms.filters
    options:
      heading: ui.filters
      show_root_full_path: false

::: paive.components._layout.flow
    options:
      heading: ui.flow
      show_root_full_path: false

::: paive.components._forms.form
    options:
      heading: ui.form
      show_root_full_path: false

::: paive.components._forms.form_actions
    options:
      heading: ui.form_actions
      show_root_full_path: false

::: paive.components._graph.graph
    options:
      heading: ui.graph
      show_root_full_path: false

::: paive.components._layout.grid
    options:
      heading: ui.grid
      show_root_full_path: false

::: paive.components._charts.grouped_bar_chart
    options:
      heading: ui.grouped_bar_chart
      show_root_full_path: false

::: paive.components._containers.header_bar
    options:
      heading: ui.header_bar
      show_root_full_path: false

::: paive.components._text.heading
    options:
      heading: ui.heading
      show_root_full_path: false

::: paive.components._fields.hidden
    options:
      heading: ui.hidden
      show_root_full_path: false

::: paive.components._layout.hstack
    options:
      heading: ui.hstack
      show_root_full_path: false

::: paive.components._icons.icon
    options:
      heading: ui.icon
      show_root_full_path: false

::: paive.components._buttons.icon_button
    options:
      heading: ui.icon_button
      show_root_full_path: false

::: paive.components._text.image
    options:
      heading: ui.image
      show_root_full_path: false

::: paive.components._data.json_block
    options:
      heading: ui.json_block
      show_root_full_path: false

::: paive.components._editors.json_editor
    options:
      heading: ui.json_editor
      show_root_full_path: false

::: paive.components._data.json_view
    options:
      heading: ui.json_view
      show_root_full_path: false

::: paive.components._text.kbd
    options:
      heading: ui.kbd
      show_root_full_path: false

::: paive.components._data.key_values
    options:
      heading: ui.key_values
      show_root_full_path: false

::: paive.components._feedback.lazy
    options:
      heading: ui.lazy
      show_root_full_path: false

::: paive.components._charts.line_chart
    options:
      heading: ui.line_chart
      show_root_full_path: false

::: paive.components._text.link
    options:
      heading: ui.link
      show_root_full_path: false

::: paive.components._buttons.link_button
    options:
      heading: ui.link_button
      show_root_full_path: false

::: paive.components._lists.list_row
    options:
      heading: ui.list_row
      show_root_full_path: false

::: paive.components._lists.list_view
    options:
      heading: ui.list_view
      show_root_full_path: false

::: paive.components._navigation.load_more
    options:
      heading: ui.load_more
      show_root_full_path: false

::: paive.components._feedback.loading
    options:
      heading: ui.loading
      show_root_full_path: false

::: paive.components._markdown.markdown
    options:
      heading: ui.markdown
      show_root_full_path: false

::: paive.components._editors.markdown_editor
    options:
      heading: ui.markdown_editor
      show_root_full_path: false

::: paive.components._menus.menu
    options:
      heading: ui.menu
      show_root_full_path: false

::: paive.components._feedback.message
    options:
      heading: ui.message
      show_root_full_path: false

::: paive.components._feedback.meter
    options:
      heading: ui.meter
      show_root_full_path: false

::: paive.components._fields.month_field
    options:
      heading: ui.month_field
      show_root_full_path: false

::: paive.components._combobox.multi_select
    options:
      heading: ui.multi_select
      show_root_full_path: false

::: paive.components._lists.nav_list
    options:
      heading: ui.nav_list
      show_root_full_path: false

::: paive.components._navigation.nav_tabs
    options:
      heading: ui.nav_tabs
      show_root_full_path: false

::: paive.components._fields.password_field
    options:
      heading: ui.password_field
      show_root_full_path: false

::: paive.components._fields.number_field
    options:
      heading: ui.number_field
      show_root_full_path: false

::: paive.components._overlays.open_dialog
    options:
      heading: ui.open_dialog
      show_root_full_path: false

::: paive.components._navigation.pagination
    options:
      heading: ui.pagination
      show_root_full_path: false

::: paive.components._overlays.popover
    options:
      heading: ui.popover
      show_root_full_path: false

::: paive.components._feedback.progress
    options:
      heading: ui.progress
      show_root_full_path: false

::: paive.components._fields.radio_group
    options:
      heading: ui.radio_group
      show_root_full_path: false

::: paive.components._layout.scroll_area
    options:
      heading: ui.scroll_area
      show_root_full_path: false

::: paive.components._layout.region
    options:
      heading: ui.region
      show_root_full_path: false

::: paive.components._inputs.search
    options:
      heading: ui.search
      show_root_full_path: false

::: paive.components._containers.section
    options:
      heading: ui.section
      show_root_full_path: false

::: paive.components._inputs.segmented
    options:
      heading: ui.segmented
      show_root_full_path: false

::: paive.components._fields.select
    options:
      heading: ui.select
      show_root_full_path: false

::: paive.components._overlays.sheet
    options:
      heading: ui.sheet
      show_root_full_path: false

::: paive.components._feedback.skeleton
    options:
      heading: ui.skeleton
      show_root_full_path: false

::: paive.components._fields.slider
    options:
      heading: ui.slider
      show_root_full_path: false

::: paive.components._layout.spacer
    options:
      heading: ui.spacer
      show_root_full_path: false

::: paive.components._charts.sparkline
    options:
      heading: ui.sparkline
      show_root_full_path: false

::: paive.components._feedback.spinner
    options:
      heading: ui.spinner
      show_root_full_path: false

::: paive.components._containers.split_view
    options:
      heading: ui.split_view
      show_root_full_path: false

::: paive.components._layout.stat
    options:
      heading: ui.stat
      show_root_full_path: false

::: paive.components._layout.stats
    options:
      heading: ui.stats
      show_root_full_path: false

::: paive.components._lists.steps
    options:
      heading: ui.steps
      show_root_full_path: false

::: paive.components._combobox.suggested
    options:
      heading: ui.suggested
      show_root_full_path: false

::: paive.components._fields.switch
    options:
      heading: ui.switch
      show_root_full_path: false

::: paive.components._data.table
    options:
      heading: ui.table
      show_root_full_path: false

::: paive.components._navigation.tabs
    options:
      heading: ui.tabs
      show_root_full_path: false

::: paive.components._text.tag
    options:
      heading: ui.tag
      show_root_full_path: false

::: paive.components._text.text
    options:
      heading: ui.text
      show_root_full_path: false

::: paive.components._fields.text_area
    options:
      heading: ui.text_area
      show_root_full_path: false

::: paive.components._diff.text_diff
    options:
      heading: ui.text_diff
      show_root_full_path: false

::: paive.components._fields.time_field
    options:
      heading: ui.time_field
      show_root_full_path: false

::: paive.components._timeline.timeline
    options:
      heading: ui.timeline
      show_root_full_path: false

::: paive.components._timeline.timeline_entries
    options:
      heading: ui.timeline_entries
      show_root_full_path: false

::: paive.components._toasts.toast
    options:
      heading: ui.toast
      show_root_full_path: false

::: paive.components._toasts.toast_region
    options:
      heading: ui.toast_region
      show_root_full_path: false

::: paive.components._containers.toolbar
    options:
      heading: ui.toolbar
      show_root_full_path: false

::: paive.components._overlays.tooltip
    options:
      heading: ui.tooltip
      show_root_full_path: false

::: paive.components._chat.typing
    options:
      heading: ui.typing
      show_root_full_path: false

::: paive.components._forms.unsaved_status
    options:
      heading: ui.unsaved_status
      show_root_full_path: false

::: paive.components._text.visually_hidden
    options:
      heading: ui.visually_hidden
      show_root_full_path: false

::: paive.components._layout.vstack
    options:
      heading: ui.vstack
      show_root_full_path: false

::: paive.components._waterfall.waterfall
    options:
      heading: ui.waterfall
      show_root_full_path: false

::: paive.components._fields.week_field
    options:
      heading: ui.week_field
      show_root_full_path: false
