from datetime import datetime
from enum import IntEnum
from functools import partial
from threading import Event

from PyQt5.QtCore import QSettings, QSignalBlocker, QThreadPool, QTimer, Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
    QProgressBar, QPushButton, QSizePolicy, QStackedWidget, QTabBar, QVBoxLayout, QWidget,
)

from .. import charts
from ..market.history import prepare_history
from ..market.listings import RECENT_DAYS, import_listing_dates, load_listing_dates, recent_stocks
from ..market.nifty import load_constituents, refresh_constituents
from ..market.stocks import directory_edition, load_directory, refresh_directory, search_stocks
from ..scanner import scan_uptrends
from ..settings import DOWN_COLOR, INDICATOR_LENGTHS, INTERVAL, MARKET_TIMEZONE, PERIOD, TEXT_COLOR, UP_COLOR
from .chart_view import ChartView
from .workers import Worker


class WatchlistTab(IntEnum):
    ALL = 0
    UPTREND = 1
    RECENT = 2
    STARRED = 3


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('SuperTrend — NSE charts')

        self.ticker = None
        self.preferences = QSettings('SuperTrend', 'Charting Tool')
        self.starred = set(self.preferences.value('starredTickers', [], type=list))
        self.nifty_members = load_constituents()
        self.nifty_loading = False
        self.nifty_error = ''
        self.directory = load_directory()
        self.stocks = self.directory.stocks
        self.preparing = False
        self.history_date = datetime.now(MARKET_TIMEZONE).date()
        self.completed_history_date = None
        self.history_error = ''
        self.directory_error = ''
        self.listing_dates = load_listing_dates()
        self.listing_error = ''
        self.request_id = 0
        self.scan_running = False
        self.scan_stale = False
        self.scan_result = None
        self.scan_error = ''
        self.visible_tickers = ()
        self.scan_stop = Event()
        self.scan_tickers = ()
        self.directory_pool = QThreadPool(self)
        self.directory_pool.setMaxThreadCount(1)
        self.nifty_pool = QThreadPool(self)
        self.nifty_pool.setMaxThreadCount(1)
        self.chart_pool = QThreadPool(self)
        self.chart_pool.setMaxThreadCount(1)
        self.scan_pool = QThreadPool(self)
        self.scan_pool.setMaxThreadCount(1)

        container = QWidget()
        workspace = QHBoxLayout(container)
        workspace.setContentsMargins(0, 0, 0, 0)
        workspace.setSpacing(0)
        self.sidebar = self.create_sidebar()
        workspace.addWidget(self.sidebar)
        workspace.addWidget(self.create_chart_card(), 1)
        self.setCentralWidget(container)
        self.refresh_tickers()
        self.setMinimumSize(720, 460)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1280, int(screen.width() * 0.94)), min(820, int(screen.height() * 0.9)))
        self.directory_timer = QTimer(self)
        self.directory_timer.timeout.connect(self.start_directory_refresh)
        self.directory_timer.start(15 * 60 * 1000)
        self.scan_timer = QTimer(self)
        self.scan_timer.timeout.connect(self.refresh_stale_scan)
        self.scan_timer.start(60 * 1000)
        QTimer.singleShot(0, self.start_directory_refresh)

    def start_directory_refresh(self):
        today = datetime.now(MARKET_TIMEZONE).date()
        directory_due = self.directory.edition != directory_edition()
        if self.preparing or self.scan_stop.is_set():
            return
        if not directory_due and self.completed_history_date == today:
            return
        self.preparing = True
        self.history_error = ''
        self.sync_status.setText('Checking NSE stock list…')
        self.refresh_tickers()
        if not directory_due:
            self.start_history_download()
            return
        worker = Worker(0, refresh_directory, 'Could not refresh the stock list.')
        worker.signals.finished.connect(self.finish_directory_refresh)
        self.directory_pool.start(worker)

    def finish_directory_refresh(self, request_id, directory, error):
        self.directory_error = error
        if self.scan_stop.is_set():
            return
        if directory is not None:
            self.scan_stale |= self.stocks.keys() != directory.stocks.keys()
            self.directory = directory
            self.stocks = directory.stocks
        self.start_history_download()

    def start_history_download(self):
        today = datetime.now(MARKET_TIMEZONE).date()
        self.scan_stale |= today != self.history_date
        self.history_date = today
        tickers = tuple(self.stocks)
        self.history_progress.setRange(0, len(tickers))
        self.history_progress.setValue(0)
        self.sync_status.setText('Checking saved prices…')
        self.refresh_tickers()
        worker = Worker(today.toordinal(),
                        partial(prepare_history, tickers, today.strftime('%d-%m-%Y'), self.scan_stop,
                                preferred_ticker=lambda: self.ticker),
                        'Price history could not be prepared. Retry to resume.', report_progress=True)
        worker.signals.progress.connect(self.update_history_download)
        worker.signals.finished.connect(self.finish_history_download)
        self.directory_pool.start(worker)

    def update_history_download(self, progress):
        self.history_progress.setValue(progress.completed)
        message = f'Prices synced {progress.completed:,}/{progress.total:,}'
        if progress.wait_seconds:
            message += f'\nYahoo cooldown · {progress.wait_seconds}s'
        self.sync_status.setText(message)
        if progress.saved_ticker:
            self.scan_stale = True
            if progress.saved_ticker == self.ticker:
                self.load_chart(self.ticker)

    def finish_history_download(self, day, result, error):
        self.preparing = False
        if self.scan_stop.is_set():
            return
        self.history_error = error
        if not error:
            self.completed_history_date = datetime.fromordinal(day).date()
        self.sync_status.setText(error)
        self.refresh_tickers()
        self.refresh_stale_scan()
        if self.state_title.text() == 'Waiting for prices' and self.ticker in self.stocks:
            self.load_chart(self.ticker)

    def refresh_stale_scan(self):
        if self.tabs.currentIndex() == WatchlistTab.UPTREND and self.scan_stale and not self.scan_error:
            self.start_scan()

    def label(self, text, name):
        label = QLabel(text)
        label.setObjectName(name)
        return label

    def create_sidebar(self):
        sidebar = QFrame()
        sidebar.setObjectName('sidebar')
        sidebar.setFixedWidth(251)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        controls = QVBoxLayout()
        controls.setContentsMargins(14, 18, 14, 8)
        controls.setSpacing(12)
        heading = QHBoxLayout()
        heading.addWidget(self.label('Watchlist', 'sidebarTitle'))
        heading.addStretch()
        self.match_count = self.label('', 'matchCount')
        heading.addWidget(self.match_count)
        controls.addLayout(heading)

        self.search = QLineEdit()
        self.search.setPlaceholderText('Find a stock…')
        self.search.setAccessibleName('Search by symbol or company name')
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh_tickers)
        self.search.returnPressed.connect(self.select_first_match)
        controls.addWidget(self.search)

        self.nifty_toggle = QPushButton('Nifty 750')
        self.nifty_toggle.setObjectName('niftyToggle')
        self.nifty_toggle.setCheckable(True)
        self.nifty_toggle.setToolTip('Show only Nifty Total Market constituents in every tab')
        self.nifty_toggle.toggled.connect(self.change_nifty_filter)
        controls.addWidget(self.nifty_toggle, alignment=Qt.AlignLeft)

        self.tabs = QTabBar()
        self.tabs.setAccessibleName('Watchlist filter')
        self.tabs.setDrawBase(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setExpanding(False)
        self.tabs.setMinimumWidth(0)
        self.tabs.addTab('All')
        self.tabs.addTab('Uptrend')
        self.tabs.addTab('Recent')
        self.tabs.setTabToolTip(WatchlistTab.RECENT, 'Recently listed NSE stocks')
        self.tabs.addTab('★')
        self.tabs.setTabToolTip(WatchlistTab.STARRED, 'Starred stocks')
        self.tabs.setAccessibleTabName(WatchlistTab.STARRED, 'Starred stocks')
        self.tabs.currentChanged.connect(self.change_tab)
        controls.addWidget(self.tabs)
        layout.addLayout(controls)

        self.ticker_list = QListWidget()
        self.ticker_list.setAccessibleName('NSE tickers')
        self.ticker_list.setUniformItemSizes(True)
        self.ticker_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.ticker_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.ticker_list.customContextMenuRequested.connect(self.show_ticker_menu)
        self.ticker_list.currentItemChanged.connect(self.select_ticker)
        layout.addWidget(self.ticker_list, 1)

        footer = QFrame()
        self.sidebar_footer = footer
        footer.setObjectName('sidebarFooter')
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(14, 9, 14, 12)
        footer_layout.setSpacing(6)
        self.sidebar_status = self.label('', 'sidebarStatus')
        self.sidebar_status.setWordWrap(True)
        footer_layout.addWidget(self.sidebar_status)
        self.sync_status = self.label('', 'sidebarStatus')
        self.sync_status.setWordWrap(True)
        footer_layout.addWidget(self.sync_status)
        self.history_progress = QProgressBar()
        self.history_progress.setAccessibleName('Price history download progress')
        self.history_progress.setTextVisible(False)
        footer_layout.addWidget(self.history_progress)
        self.history_retry = QPushButton('Resume price sync')
        self.history_retry.clicked.connect(self.start_directory_refresh)
        footer_layout.addWidget(self.history_retry, alignment=Qt.AlignLeft)
        self.scan_progress = QProgressBar()
        self.scan_progress.setAccessibleName('Uptrend scan progress')
        self.scan_progress.setTextVisible(False)
        self.scan_progress.hide()
        footer_layout.addWidget(self.scan_progress)
        self.scan_retry = QPushButton('Retry scan')
        self.scan_retry.clicked.connect(self.start_scan)
        self.scan_retry.hide()
        footer_layout.addWidget(self.scan_retry, alignment=Qt.AlignLeft)
        self.listing_import = QPushButton('Import listing dates')
        self.listing_import.clicked.connect(self.import_listings)
        footer_layout.addWidget(self.listing_import, alignment=Qt.AlignLeft)
        layout.addWidget(footer)
        return sidebar

    def create_chart_card(self):
        card = QFrame()
        card.setObjectName('chartCard')
        layout = QVBoxLayout(card)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QFrame()
        header.setObjectName('chartHeader')
        heading = QHBoxLayout(header)
        heading.setContentsMargins(24, 15, 24, 15)
        heading.setSpacing(15)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        self.chart_title = self.label('Price history', 'chartTitle')
        self.chart_detail = self.label('', 'muted')
        self.chart_detail.setWordWrap(True)
        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        title_row.addWidget(self.chart_title)
        self.star_button = QPushButton('☆')
        self.star_button.setObjectName('tickerStar')
        self.star_button.setFixedSize(34, 34)
        self.star_button.clicked.connect(lambda: self.toggle_star(self.ticker))
        self.star_button.hide()
        title_row.addWidget(self.star_button)
        title_row.addStretch()
        titles.addLayout(title_row)
        titles.addWidget(self.chart_detail)
        heading.addLayout(titles, 1)

        self.signal_panel = QWidget()
        panel = QVBoxLayout(self.signal_panel)
        panel.setContentsMargins(0, 0, 0, 0)
        panel.setSpacing(4)
        panel.addWidget(self.label('Latest SuperTrend', 'signalHeading'))
        columns = QHBoxLayout()
        columns.setSpacing(14)
        self.signal_directions = []
        for length, multiplier in INDICATOR_LENGTHS:
            column = QVBoxLayout()
            column.setSpacing(2)
            column.addWidget(self.label(f'{length} × {multiplier}', 'signalSetting'))
            direction = self.label('', 'signalDirection')
            column.addWidget(direction)
            self.signal_directions.append(direction)
            columns.addLayout(column)
        panel.addLayout(columns)
        self.signal_panel.hide()
        heading.addWidget(self.signal_panel, alignment=Qt.AlignVCenter)
        layout.addWidget(header)

        self.chart_stack = QStackedWidget()
        self.chart_view = ChartView()
        self.chart_stack.addWidget(self.chart_view)

        self.chart_state = QWidget()
        state = QVBoxLayout(self.chart_state)
        state.setContentsMargins(24, 24, 24, 24)
        state.setSpacing(8)
        state.addStretch()

        self.state_title = self.label('', 'stateTitle')
        self.state_title.setAlignment(Qt.AlignCenter)
        state.addWidget(self.state_title)
        self.state_body = self.label('', 'stateBody')
        self.state_body.setAlignment(Qt.AlignCenter)
        self.state_body.setWordWrap(True)
        state.addWidget(self.state_body)

        self.retry = QPushButton('Retry')
        self.retry.setCursor(Qt.PointingHandCursor)
        self.retry.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.retry.clicked.connect(self.retry_current_state)
        state.addWidget(self.retry, alignment=Qt.AlignHCenter)
        state.addStretch()

        self.chart_stack.addWidget(self.chart_state)
        layout.addWidget(self.chart_stack, 1)
        self.show_state('Select a ticker', 'Use the watchlist to open a price chart.')
        return card

    def refresh_tickers(self):
        tab = self.tabs.currentIndex()
        is_uptrend = tab == WatchlistTab.UPTREND
        is_recent = tab == WatchlistTab.RECENT
        is_starred = tab == WatchlistTab.STARRED
        nifty_only = self.nifty_toggle.isChecked()
        result = self.scan_result
        if is_recent:
            stocks = recent_stocks(self.stocks.values(), self.listing_dates)
        elif is_uptrend:
            stocks = [self.stocks[ticker] for ticker in (result.tickers if result else ()) if ticker in self.stocks]
        elif is_starred:
            stocks = [stock for stock in self.stocks.values() if stock.ticker in self.starred]
        else:
            stocks = self.stocks.values()
        if nifty_only:
            stocks = [stock for stock in stocks if stock.symbol in self.nifty_members]
        search = self.search.text().strip()
        matches = search_stocks(stocks, search)
        rows = tuple((stock, self.listing_dates[stock.isin] if is_recent else None,
                      not is_starred and stock.ticker in self.starred)
                     for stock in matches)

        if rows != self.visible_tickers:
            self.visible_tickers = rows
            scrollbar = self.ticker_list.verticalScrollBar()
            scroll = scrollbar.value()
            with QSignalBlocker(self.ticker_list):
                self.ticker_list.clear()
                for stock, listed, starred in rows:
                    label = f'{stock.symbol}  ★' if starred else stock.symbol
                    if listed:
                        label += f'\n{listed:%d %b %Y}'
                    item = QListWidgetItem(label)
                    item.setData(Qt.UserRole, stock.ticker)
                    description = f'{label}\n{stock.name}' if stock.name else label
                    item.setToolTip(description)
                    item.setData(Qt.AccessibleTextRole, description)
                    self.ticker_list.addItem(item)
                    if stock.ticker == self.ticker:
                        self.ticker_list.setCurrentItem(item)
                scrollbar.setValue(scroll)

        scanning = is_uptrend and self.scan_running
        missing_history = result.unavailable - result.short_history if result else 0
        self.scan_progress.setVisible(scanning)
        self.scan_retry.setVisible(is_uptrend and not scanning and bool(self.scan_error))
        self.listing_import.setVisible(is_recent)
        self.match_count.setText(f'{len(matches):,}')
        self.match_count.setAccessibleName(f'{len(matches):,} matching stocks')
        status = ''
        if search and not matches:
            status = 'No matching tickers'
        if scanning:
            checked = result.checked if result else 0
            self.scan_progress.setValue(checked)
            status += f'\n{checked:,} of {len(self.scan_tickers):,} checked'
        elif is_uptrend and self.scan_error:
            status = self.scan_error
        elif is_uptrend and result:
            if not result.tickers and not search:
                status = 'No tickers with all 3 trends up' if result.unavailable < result.checked else 'No usable Uptrend results'
            if result.short_history:
                required_bars = max(length for length, _ in INDICATOR_LENGTHS)
                status += f'\n{result.short_history:,} waiting for {required_bars} daily bars'
            if missing_history:
                status += f'\n{missing_history:,} without usable history'
            if result.cached_history:
                status += f'\n{result.cached_history:,} using older prices'
        if is_recent:
            if self.listing_error:
                status = self.listing_error
            elif not self.listing_dates:
                status = 'Import an NSE securities CSV to see listing dates.'
            elif not stocks:
                status = f'No imported listings in the last {RECENT_DAYS} days'
            else:
                status += f'\nListed in the last {RECENT_DAYS} days'
        if not is_uptrend and self.directory_error:
            source = 'saved' if self.directory.edition else 'bundled'
            status += f'\nRefresh failed. Showing {source} stocks.'
        if is_starred and not self.starred:
            status = 'Star a stock beside its chart title.'
        elif is_starred and nifty_only and not stocks:
            status = 'No starred Nifty 750 stocks.'
        if nifty_only and self.nifty_error:
            status += f'\n{self.nifty_error}'
        elif nifty_only and self.nifty_loading and not self.nifty_members:
            status = 'Loading Nifty 750 constituents…'
        self.sidebar_status.setText(status.strip())
        self.sidebar_status.setVisible(bool(status))
        self.sync_status.setVisible(self.preparing or bool(self.history_error))
        self.history_progress.setVisible(self.preparing)
        self.history_retry.setVisible(bool(self.history_error))
        self.sidebar_footer.setVisible(bool(status) or scanning or is_recent or self.preparing or bool(self.history_error))

    def change_nifty_filter(self, enabled):
        if enabled and not self.nifty_loading:
            self.nifty_loading = True
            self.nifty_error = ''
            worker = Worker(0, refresh_constituents, 'Could not download the Nifty 750 list.')
            worker.signals.finished.connect(self.finish_nifty_refresh)
            self.nifty_pool.start(worker)
        self.refresh_tickers()

    def finish_nifty_refresh(self, request_id, members, error):
        self.nifty_loading = False
        if members is not None:
            self.nifty_members = members
        if error:
            self.nifty_error = ('Using the saved Nifty 750 list.' if self.nifty_members else
                                'Nifty 750 list unavailable. Toggle the filter to retry.')
        self.refresh_tickers()

    def toggle_star(self, ticker):
        if ticker is None:
            return
        self.starred.symmetric_difference_update({ticker})
        self.preferences.setValue('starredTickers', sorted(self.starred))
        self.preferences.sync()
        self.update_star_button()
        self.refresh_tickers()

    def update_star_button(self):
        starred = self.ticker in self.starred
        label = 'Remove star' if starred else 'Star this stock'
        self.star_button.setText('★' if starred else '☆')
        self.star_button.setAccessibleName(label)
        self.star_button.setToolTip(label)
        self.star_button.setVisible(self.ticker is not None)

    def show_ticker_menu(self, position):
        item = self.ticker_list.itemAt(position)
        if item is None:
            return
        ticker = item.data(Qt.UserRole)
        menu = QMenu(self.ticker_list)
        action = menu.addAction('Remove star' if ticker in self.starred else 'Star this stock')
        if menu.exec_(self.ticker_list.viewport().mapToGlobal(position)) == action:
            self.toggle_star(ticker)

    def import_listings(self):
        paths, _ = QFileDialog.getOpenFileNames(self, 'Import NSE securities CSV files', '', 'CSV files (*.csv)')
        if not paths:
            return
        try:
            self.listing_dates = import_listing_dates(paths)
            self.listing_error = ''
        except (OSError, ValueError) as exc:
            self.listing_error = f'Could not import listing dates. {exc}'
        self.refresh_tickers()

    def select_first_match(self):
        if self.ticker_list.count():
            self.ticker_list.setCurrentRow(0)

    def change_tab(self, index):
        if index == WatchlistTab.UPTREND and (self.scan_result is None or self.scan_stale) and not self.scan_error:
            self.start_scan()
        self.refresh_tickers()

    def start_scan(self):
        if self.scan_running or self.scan_stop.is_set():
            return
        self.scan_running = True
        self.scan_stale = False
        self.scan_error = ''
        self.scan_result = None
        self.scan_tickers = tuple(self.stocks)
        self.scan_progress.setRange(0, len(self.scan_tickers))
        worker = Worker(0, partial(scan_uptrends, self.scan_stop, tickers=self.scan_tickers,
                                   cache_date=self.history_date.strftime('%d-%m-%Y')),
                        'Scan interrupted. Retry to check remaining tickers.',
                        report_progress=True)
        worker.signals.progress.connect(self.update_scan)
        worker.signals.finished.connect(self.finish_scan)
        self.scan_pool.start(worker)
        self.refresh_tickers()

    def update_scan(self, result):
        self.scan_result = result
        if self.tabs.currentIndex() == WatchlistTab.UPTREND:
            self.refresh_tickers()

    def finish_scan(self, request_id, result, error):
        self.scan_running = False
        self.scan_error = error
        self.update_scan(result if result is not None else self.scan_result)

    def select_ticker(self, item, previous):
        if item:
            ticker = item.data(Qt.UserRole)
            if ticker != self.ticker:
                self.load_chart(ticker)

    def load_chart(self, ticker):
        self.ticker = ticker
        self.update_star_button()
        self.request_id += 1
        self.chart_title.setText(ticker)
        self.chart_detail.clear()
        self.signal_panel.hide()
        self.show_state('Loading chart', f'Drawing {ticker} from saved prices.')
        self.chart_pool.clear()
        worker = Worker(self.request_id, partial(charts.get_chart, ticker, stocks=self.stocks, today=self.history_date),
                        'The chart could not be generated. Try loading it again.')
        worker.signals.finished.connect(self.finish_chart)
        self.chart_pool.start(worker)

    def finish_chart(self, request_id, result, error):
        if request_id != self.request_id:
            return
        if error:
            if self.preparing and error == charts.NO_LOCAL_HISTORY:
                self.show_state('Waiting for prices', f'{self.ticker} is prioritized in the background sync.')
                return
            self.show_state('Chart unavailable', error, retry=True)
            return
        pixmap = QPixmap(str(result.path))
        if pixmap.isNull():
            self.show_state('Chart unavailable', 'The chart image could not be read. Try loading it again.', retry=True)
            return

        timeframe = 'Daily / 1 year' if (INTERVAL, PERIOD) == ('1d', '1y') else f'{INTERVAL} / {PERIOD}'
        prefix = 'Cached through' if result.historical else 'Through'
        self.chart_detail.setText(f'{timeframe}\n{prefix} {result.last_session:%d %b %Y}')
        for indicator, direction in zip(self.signal_directions, result.directions):
            label, color = {True: ('Up', UP_COLOR), False: ('Down', DOWN_COLOR), None: ('Unavailable', TEXT_COLOR)}[direction]
            indicator.setText(label)
            indicator.setStyleSheet(f'color: {color};')
        self.signal_panel.show()
        self.chart_view.pixmap = pixmap
        self.chart_view.update()
        self.chart_stack.setCurrentWidget(self.chart_view)

    def show_state(self, title, message, retry=False):
        self.state_title.setText(title)
        self.state_body.setText(message)
        self.retry.setVisible(retry)
        self.chart_stack.setCurrentWidget(self.chart_state)

    def retry_current_state(self):
        if self.ticker:
            self.load_chart(self.ticker)

    def resizeEvent(self, event):
        self.sidebar.setFixedWidth(min(251, max(190, int(event.size().width() * 0.23))))
        super().resizeEvent(event)

    def closeEvent(self, event):
        self.scan_stop.set()
        self.directory_timer.stop()
        self.scan_timer.stop()
        self.chart_pool.clear()
        super().closeEvent(event)
