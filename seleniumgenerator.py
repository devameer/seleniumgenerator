#!/usr/bin/env python3
"""
Selenium WebDriver Interaction Recorder
Similar to Playwright's codegen, this tool opens a real browser with WebDriver
and records user interactions to generate Python Selenium code.
"""

import time
import json
import threading
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox, filedialog
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException
import subprocess
import sys
import os
from datetime import datetime

class SeleniumRecorder:
    def __init__(self):
        self.driver = None
        self.is_recording = False
        self.actions = []
        self.monitoring_thread = None
        self.last_url = ""
        self.last_page_source_hash = ""
        
        # Create GUI
        self.setup_gui()
        
    def setup_gui(self):
        """Setup the GUI interface"""
        self.root = tk.Tk()
        self.root.title("Selenium WebDriver Recorder")
        self.root.geometry("1000x700")
        
        # Main frame
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Configure grid weights
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(3, weight=1)
        
        # URL Frame
        url_frame = ttk.LabelFrame(main_frame, text="Browser Control", padding="5")
        url_frame.grid(row=0, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=5)
        url_frame.columnconfigure(1, weight=1)
        
        ttk.Label(url_frame, text="URL:").grid(row=0, column=0, padx=5, sticky=tk.W)
        self.url_var = tk.StringVar(value="https://httpbin.org/forms/post")
        self.url_entry = ttk.Entry(url_frame, textvariable=self.url_var, font=("Consolas", 10))
        self.url_entry.grid(row=0, column=1, padx=5, sticky=(tk.W, tk.E))
        
        # Browser buttons
        browser_buttons_frame = ttk.Frame(url_frame)
        browser_buttons_frame.grid(row=0, column=2, padx=5)
        
        self.launch_btn = ttk.Button(browser_buttons_frame, text="🚀 Launch Browser", 
                                   command=self.launch_browser)
        self.launch_btn.pack(side=tk.LEFT, padx=2)
        
        self.navigate_btn = ttk.Button(browser_buttons_frame, text="🔗 Navigate", 
                                     command=self.navigate_to_url, state=tk.DISABLED)
        self.navigate_btn.pack(side=tk.LEFT, padx=2)
        
        self.close_btn = ttk.Button(browser_buttons_frame, text="❌ Close Browser", 
                                  command=self.close_browser, state=tk.DISABLED)
        self.close_btn.pack(side=tk.LEFT, padx=2)
        
        # Recording Frame
        recording_frame = ttk.LabelFrame(main_frame, text="Recording Control", padding="5")
        recording_frame.grid(row=1, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=5)
        
        self.record_btn = ttk.Button(recording_frame, text="🔴 Start Recording", 
                                   command=self.toggle_recording, state=tk.DISABLED)
        self.record_btn.pack(side=tk.LEFT, padx=5)
        
        self.clear_btn = ttk.Button(recording_frame, text="🗑️ Clear Actions", 
                                  command=self.clear_actions)
        self.clear_btn.pack(side=tk.LEFT, padx=5)
        
        self.save_btn = ttk.Button(recording_frame, text="💾 Save Code", 
                                 command=self.save_code)
        self.save_btn.pack(side=tk.LEFT, padx=5)
        
        # Status
        self.status_var = tk.StringVar(value="Ready - Click 'Launch Browser' to start")
        self.status_label = ttk.Label(recording_frame, textvariable=self.status_var, 
                                    foreground="blue")
        self.status_label.pack(side=tk.RIGHT, padx=5)
        
        # Actions Frame
        actions_frame = ttk.LabelFrame(main_frame, text="Recorded Actions", padding="5")
        actions_frame.grid(row=2, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=(0, 5))
        actions_frame.columnconfigure(0, weight=1)
        actions_frame.rowconfigure(0, weight=1)
        
        # Actions listbox with scrollbar
        self.actions_listbox = tk.Listbox(actions_frame, font=("Consolas", 9))
        actions_scrollbar = ttk.Scrollbar(actions_frame, orient=tk.VERTICAL, 
                                        command=self.actions_listbox.yview)
        self.actions_listbox.configure(yscrollcommand=actions_scrollbar.set)
        
        self.actions_listbox.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        actions_scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))
        
        # Generated Code Frame
        code_frame = ttk.LabelFrame(main_frame, text="Generated Python Selenium Code", padding="5")
        code_frame.grid(row=2, column=1, rowspan=2, sticky=(tk.W, tk.E, tk.N, tk.S))
        code_frame.columnconfigure(0, weight=1)
        code_frame.rowconfigure(0, weight=1)
        
        self.code_text = scrolledtext.ScrolledText(code_frame, font=("Consolas", 10), 
                                                 wrap=tk.WORD)
        self.code_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Instructions Frame
        instructions_frame = ttk.LabelFrame(main_frame, text="Instructions", padding="5")
        instructions_frame.grid(row=3, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(5, 0))
        
        instructions_text = """
1. Click 'Launch Browser' to start a new browser session
2. Navigate to any website using the URL field
3. Click 'Start Recording' to begin capturing interactions
4. Interact with the webpage (click, type, select, etc.)
5. View recorded actions in the list on the left
6. See generated Python Selenium code on the right
7. Save the generated code to a file when done

Note: Make sure you have ChromeDriver installed and in your PATH
"""
        instructions_label = ttk.Label(instructions_frame, text=instructions_text, 
                                     justify=tk.LEFT, font=("Arial", 9))
        instructions_label.pack(anchor=tk.W)
        
        # Initialize code display
        self.update_code_display()
        
    def launch_browser(self):
        """Launch a new browser session with WebDriver"""
        try:
            # Setup Chrome options
            chrome_options = Options()
            chrome_options.add_argument("--disable-blink-features=AutomationControlled")
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)
            
            # Try to launch Chrome WebDriver
            self.driver = webdriver.Chrome(options=chrome_options)
            
            # Execute script to hide automation indicators
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            
            self.driver.maximize_window()
            
            # Navigate to initial URL
            self.navigate_to_url()
            
            # Update UI state
            self.launch_btn.config(state=tk.DISABLED)
            self.navigate_btn.config(state=tk.NORMAL)
            self.close_btn.config(state=tk.NORMAL)
            self.record_btn.config(state=tk.NORMAL)
            
            self.update_status("Browser launched successfully! Ready to navigate and record.")
            
        except WebDriverException as e:
            error_msg = f"Failed to launch browser: {str(e)}\n\nMake sure ChromeDriver is installed and in your PATH."
            messagebox.showerror("Browser Launch Error", error_msg)
            self.update_status("Error: Failed to launch browser")
            
        except Exception as e:
            messagebox.showerror("Unexpected Error", f"An unexpected error occurred: {str(e)}")
            self.update_status("Error: Unexpected error occurred")
    
    def navigate_to_url(self):
        """Navigate to the specified URL"""
        if not self.driver:
            return
            
        try:
            url = self.url_var.get().strip()
            if not url.startswith(('http://', 'https://')):
                url = 'https://' + url
                self.url_var.set(url)
            
            self.driver.get(url)
            self.last_url = url
            
            # Wait for page to load
            WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            
            self.update_status(f"Navigated to: {url}")
            
            # Always add navigation action (whether recording or not)
            # This ensures the initial URL is included in the generated code
            action = {
                'type': 'navigate',
                'url': url,
                'timestamp': datetime.now().strftime("%H:%M:%S")
            }
            self.add_action(action)
                
        except TimeoutException:
            self.update_status("Warning: Page took too long to load")
        except Exception as e:
            messagebox.showerror("Navigation Error", f"Failed to navigate: {str(e)}")
            self.update_status("Error: Navigation failed")
    
    def close_browser(self):
        """Close the browser and cleanup"""
        if self.is_recording:
            self.toggle_recording()
        
        if self.driver:
            try:
                self.driver.quit()
            except:
                pass
            self.driver = None
        
        # Reset UI state
        self.launch_btn.config(state=tk.NORMAL)
        self.navigate_btn.config(state=tk.DISABLED)
        self.close_btn.config(state=tk.DISABLED)
        self.record_btn.config(state=tk.DISABLED)
        
        self.update_status("Browser closed. Ready to launch new session.")
    
    def toggle_recording(self):
        """Start or stop recording user interactions"""
        if not self.driver:
            return
        
        if self.is_recording:
            self.stop_recording()
        else:
            self.start_recording()
    
    def start_recording(self):
        """Start recording user interactions"""
        self.is_recording = True
        self.record_btn.config(text="⏹️ Stop Recording", style="Accent.TButton")
        self.update_status("🔴 RECORDING - Interact with the webpage to capture actions")
        
        # Re-inject JavaScript monitoring when recording starts
        if self.driver:
            self.inject_keyboard_monitor()
        
        # Start monitoring thread
        self.monitoring_thread = threading.Thread(target=self.monitor_interactions, daemon=True)
        self.monitoring_thread.start()
    
    def stop_recording(self):
        """Stop recording user interactions"""
        self.is_recording = False
        self.record_btn.config(text="🔴 Start Recording", style="")
        self.update_status(f"Recording stopped. Captured {len(self.actions)} actions.")
    
    def inject_keyboard_monitor(self):
        """Inject JavaScript to monitor keyboard events"""
        try:
            js_code = """
            // Remove existing listeners to avoid duplicates
            if (window.seleniumRecorderInitialized) {
                return;
            }
            window.seleniumRecorderInitialized = true;
            
            // Create a global object to store events
            window.seleniumRecorderEvents = [];
            window.seleniumInputTracking = new Map();
            
            // Function to get element selector
            function getElementSelector(element) {
                if (element.id) return '#' + element.id;
                if (element.name) return '[name="' + element.name + '"]';
                if (element.className) {
                    const classes = element.className.trim().split(/\\s+/);
                    if (classes.length > 0) return '.' + classes[0];
                }
                return element.tagName.toLowerCase();
            }
            
            // Track input changes with debouncing
            function trackInputChange(element) {
                const selector = getElementSelector(element);
                const currentValue = element.value;
                
                // Clear existing timeout for this element
                const existingTimeout = window.seleniumInputTracking.get(selector);
                if (existingTimeout) {
                    clearTimeout(existingTimeout);
                }
                
                // Set new timeout to capture final value after user stops typing
                const timeout = setTimeout(() => {
                    if (element.value && element.value.trim().length > 0) {
                        const eventData = {
                            type: 'text_input',
                            value: element.value,
                            selector: selector,
                            elementType: element.type || 'text',
                            tagName: element.tagName.toLowerCase(),
                            timestamp: Date.now()
                        };
                        
                        window.seleniumRecorderEvents.push(eventData);
                        console.log('Captured text input:', eventData);
                    }
                }, 1000); // Wait 1 second after user stops typing
                
                window.seleniumInputTracking.set(selector, timeout);
            }
            
            // Monitor input and textarea elements
            document.addEventListener('input', function(event) {
                const element = event.target;
                if (element.tagName.toLowerCase() === 'input' || element.tagName.toLowerCase() === 'textarea') {
                    trackInputChange(element);
                }
            }, true);
            
            // Monitor keydown for special keys
            document.addEventListener('keydown', function(event) {
                const element = event.target;
                const key = event.key;
                
                // Only capture special keys, not regular letters/numbers
                const specialKeys = ['Enter', 'Tab', 'Escape', 'Backspace', 'Delete', 
                                   'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight',
                                   'Home', 'End', 'PageUp', 'PageDown', 'F1', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12'];
                
                if (specialKeys.includes(key) || event.ctrlKey || event.altKey || event.metaKey) {
                    const eventData = {
                        type: 'special_key',
                        key: key,
                        ctrlKey: event.ctrlKey,
                        shiftKey: event.shiftKey,
                        altKey: event.altKey,
                        metaKey: event.metaKey,
                        selector: getElementSelector(element),
                        tagName: element.tagName.toLowerCase(),
                        timestamp: Date.now()
                    };
                    
                    window.seleniumRecorderEvents.push(eventData);
                    console.log('Captured special key:', eventData);
                }
            }, true);
            
            // Monitor form submissions
            document.addEventListener('submit', function(event) {
                const form = event.target;
                const eventData = {
                    type: 'form_submit',
                    selector: getElementSelector(form),
                    timestamp: Date.now()
                };
                
                window.seleniumRecorderEvents.push(eventData);
                console.log('Captured form submit:', eventData);
            }, true);
            
            console.log('Selenium Recorder: Enhanced keyboard monitoring initialized');
            """
            
            self.driver.execute_script(js_code)
            print("JavaScript monitoring injected successfully")
        except Exception as e:
            print(f"Failed to inject keyboard monitor: {e}")
    
    def monitor_interactions(self):
        """Monitor browser for user interactions"""
        last_url = ""
        last_active_element = None
        last_page_source_hash = 0
        
        while self.is_recording and self.driver:
            try:
                current_url = self.driver.current_url
                
                # Detect URL changes (navigation)
                if current_url != last_url and last_url:
                    action = {
                        'type': 'navigate',
                        'url': current_url,
                        'timestamp': datetime.now().strftime("%H:%M:%S")
                    }
                    self.add_action(action)
                last_url = current_url
                
                # Check for keyboard/input events captured by JavaScript
                self.check_keyboard_events()
                
                # Get currently active element for click detection
                try:
                    active_element = self.driver.switch_to.active_element
                    
                    # Check if focus changed to a new element (potential click)
                    if active_element != last_active_element:
                        self.check_element_interaction(active_element, last_active_element)
                        last_active_element = active_element
                        
                except Exception:
                    pass
                
                # Check for page changes (form submissions, etc.)
                try:
                    current_hash = hash(self.driver.page_source[:1000])
                    if current_hash != last_page_source_hash and last_page_source_hash != 0:
                        # Page content changed
                        pass
                    last_page_source_hash = current_hash
                except Exception:
                    pass
                
                time.sleep(0.5)  # Check every 500ms
                
            except Exception as e:
                if self.is_recording:
                    print(f"Monitoring error: {e}")
                break
    
    def check_keyboard_events(self):
        """Check for captured keyboard events from JavaScript"""
        try:
            # Get events from JavaScript
            events = self.driver.execute_script("return window.seleniumRecorderEvents || [];")
            
            if events:
                print(f"Retrieved {len(events)} events from JavaScript")
            
            # Clear the events array to avoid reprocessing
            self.driver.execute_script("window.seleniumRecorderEvents = [];")
            
            for event_data in events:
                self.process_js_event(event_data)
                
        except Exception as e:
            print(f"Error checking keyboard events: {e}")
    
    def process_js_event(self, event_data):
        """Process events captured by JavaScript"""
        try:
            event_type = event_data.get('type')
            print(f"Processing event: {event_type}")
            
            if event_type == 'text_input':
                selector = event_data.get('selector', '')
                value = event_data.get('value', '')
                
                # Avoid duplicates
                if not self.is_duplicate_input(selector, value):
                    action = {
                        'type': 'type_text',
                        'selector': selector,
                        'value': value,
                        'input_type': event_data.get('elementType', 'text'),
                        'timestamp': datetime.now().strftime("%H:%M:%S")
                    }
                    print(f"Adding text input action: {action}")
                    self.add_action(action)
                    
            elif event_type == 'special_key':
                key = event_data.get('key', '')
                selector = event_data.get('selector', '')
                
                action = {
                    'type': 'keypress',
                    'key': key,
                    'selector': selector,
                    'modifiers': {
                        'ctrl': event_data.get('ctrlKey', False),
                        'shift': event_data.get('shiftKey', False),
                        'alt': event_data.get('altKey', False),
                        'meta': event_data.get('metaKey', False)
                    },
                    'timestamp': datetime.now().strftime("%H:%M:%S")
                }
                print(f"Adding keypress action: {action}")
                self.add_action(action)
                
            elif event_type == 'form_submit':
                selector = event_data.get('selector', '')
                action = {
                    'type': 'submit_form',
                    'selector': selector,
                    'timestamp': datetime.now().strftime("%H:%M:%S")
                }
                print(f"Adding form submit action: {action}")
                self.add_action(action)
                
        except Exception as e:
            print(f"Error processing JS event: {e}")
    
    def check_element_interaction(self, current_element, previous_element):
        """Check and record element interactions"""
        try:
            if not current_element:
                return
                
            tag_name = current_element.tag_name.lower()
            element_type = current_element.get_attribute('type') or ''
            
            # Generate selector for the element
            selector = self.generate_selector(current_element)
            
            # Detect different types of interactions
            action = None
            
            if tag_name == 'input':
                if element_type in ['text', 'email', 'password', 'search', 'url', 'tel']:
                    # Text input - will be captured by keyboard monitoring
                    pass
                elif element_type in ['checkbox', 'radio']:
                    is_checked = current_element.is_selected()
                    action = {
                        'type': 'click_checkbox' if element_type == 'checkbox' else 'click_radio',
                        'selector': selector,
                        'checked': is_checked,
                        'timestamp': datetime.now().strftime("%H:%M:%S")
                    }
                elif element_type == 'submit':
                    action = {
                        'type': 'click_submit',
                        'selector': selector,
                        'timestamp': datetime.now().strftime("%H:%M:%S")
                    }
            elif tag_name == 'select':
                # Select dropdown - will be captured by change monitoring
                pass
            elif tag_name == 'button':
                action = {
                    'type': 'click_button',
                    'selector': selector,
                    'text': current_element.text.strip(),
                    'timestamp': datetime.now().strftime("%H:%M:%S")
                }
            elif tag_name == 'a':
                href = current_element.get_attribute('href')
                action = {
                    'type': 'click_link',
                    'selector': selector,
                    'href': href,
                    'text': current_element.text.strip(),
                    'timestamp': datetime.now().strftime("%H:%M:%S")
                }
            elif current_element.is_enabled() and current_element.is_displayed():
                # Generic clickable element
                action = {
                    'type': 'click_element',
                    'selector': selector,
                    'tag': tag_name,
                    'text': current_element.text.strip()[:50],
                    'timestamp': datetime.now().strftime("%H:%M:%S")
                }
            
            if action:
                self.add_action(action)
                
        except Exception as e:
            print(f"Element interaction check error: {e}")
    
    def capture_select_value(self, element, selector):
        """Capture the selected value of a select element"""
        try:
            if not self.is_recording:
                return
                
            selected_option = element.first_selected_option
            value = selected_option.get_attribute('value')
            text = selected_option.text
            
            action = {
                'type': 'select_option',
                'selector': selector,
                'value': value,
                'text': text,
                'timestamp': datetime.now().strftime("%H:%M:%S")
            }
            self.add_action(action)
        except Exception as e:
            print(f"Select capture error: {e}")
    
    def generate_selector(self, element):
        """Generate a CSS selector for the element"""
        try:
            # Try ID first
            element_id = element.get_attribute('id')
            if element_id:
                return f"#{element_id}"
            
            # Try name attribute
            name = element.get_attribute('name')
            if name:
                return f"[name='{name}']"
            
            # Try class
            class_name = element.get_attribute('class')
            if class_name:
                classes = class_name.strip().split()
                if classes:
                    return f".{classes[0]}"
            
            # Try data attributes
            for attr in ['data-test', 'data-testid', 'data-cy']:
                value = element.get_attribute(attr)
                if value:
                    return f"[{attr}='{value}']"
            
            # Fall back to tag name with index
            tag_name = element.tag_name.lower()
            
            # Get all similar elements
            similar_elements = self.driver.find_elements(By.TAG_NAME, tag_name)
            if len(similar_elements) > 1:
                index = similar_elements.index(element) + 1
                return f"{tag_name}:nth-of-type({index})"
            else:
                return tag_name
                
        except Exception:
            return "unknown"
    
    def add_action(self, action):
        """Add an action to the list and update displays"""
        # Avoid duplicate consecutive actions
        if self.actions and self.actions[-1].get('type') == action.get('type'):
            if self.actions[-1].get('selector') == action.get('selector'):
                # Update the last action instead of adding duplicate
                self.actions[-1] = action
                self.update_actions_display()
                self.update_code_display()
                return
        
        self.actions.append(action)
        
        # Update UI in main thread
        self.root.after(0, self.update_actions_display)
        self.root.after(0, self.update_code_display)
    
    def update_actions_display(self):
        """Update the actions listbox"""
        self.actions_listbox.delete(0, tk.END)
        
        for i, action in enumerate(self.actions):
            display_text = self.format_action_display(action)
            self.actions_listbox.insert(tk.END, f"{i+1}. {display_text}")
        
        # Auto-scroll to bottom
        if self.actions:
            self.actions_listbox.see(tk.END)
    
    def format_action_display(self, action):
        """Format action for display in the listbox"""
        action_type = action['type']
        timestamp = action['timestamp']
        
        if action_type == 'navigate':
            return f"[{timestamp}] Navigate to: {action['url']}"
        elif action_type == 'type_text':
            return f"[{timestamp}] Type '{action['value']}' in {action['selector']}"
        elif action_type == 'click_button':
            return f"[{timestamp}] Click button: {action['selector']}"
        elif action_type == 'click_link':
            return f"[{timestamp}] Click link: {action['selector']}"
        elif action_type in ['click_checkbox', 'click_radio']:
            state = "checked" if action.get('checked') else "unchecked"
            return f"[{timestamp}] {action_type.replace('_', ' ').title()}: {action['selector']} ({state})"
        elif action_type == 'select_option':
            return f"[{timestamp}] Select '{action['text']}' from {action['selector']}"
        elif action_type == 'click_submit':
            return f"[{timestamp}] Click submit: {action['selector']}"
        elif action_type == 'keypress':
            modifiers = action.get('modifiers', {})
            modifier_text = ""
            if modifiers.get('ctrl'): modifier_text += "Ctrl+"
            if modifiers.get('shift'): modifier_text += "Shift+"
            if modifiers.get('alt'): modifier_text += "Alt+"
            if modifiers.get('meta'): modifier_text += "Meta+"
            return f"[{timestamp}] Press {modifier_text}{action['key']} in {action['selector']}"
        else:
            return f"[{timestamp}] {action_type}: {action.get('selector', 'N/A')}"
    
    def update_code_display(self):
        """Update the generated code display"""
        code = self.generate_python_code()
        
        self.code_text.delete(1.0, tk.END)
        self.code_text.insert(1.0, code)
    
    def generate_python_code(self):
        """Generate Python Selenium code from recorded actions"""
        if not self.actions:
            return """# No actions recorded yet.
# 1. Launch browser
# 2. Navigate to a website  
# 3. Start recording
# 4. Interact with the webpage
# 5. Generated code will appear here"""
        
        code_lines = [
            "#!/usr/bin/env python3",
            "\"\"\"",
            "Generated Selenium WebDriver script",
            f"Created on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Total actions: {len(self.actions)}",
            "\"\"\"",
            "",
            "from selenium import webdriver",
            "from selenium.webdriver.common.by import By",
            "from selenium.webdriver.support.ui import WebDriverWait, Select",
            "from selenium.webdriver.support import expected_conditions as EC",
            "from selenium.webdriver.common.keys import Keys",
            "from selenium.webdriver.chrome.options import Options",
            "import time",
            "",
            "def main():",
            "    # Setup Chrome options",
            "    chrome_options = Options()",
            "    chrome_options.add_argument('--disable-blink-features=AutomationControlled')",
            "    chrome_options.add_experimental_option('excludeSwitches', ['enable-automation'])",
            "    chrome_options.add_experimental_option('useAutomationExtension', False)",
            "",
            "    # Initialize WebDriver",
            "    driver = webdriver.Chrome(options=chrome_options)",
            "    wait = WebDriverWait(driver, 10)",
            "",
            "    try:",
            "        driver.maximize_window()",
            ""
        ]
        
        for i, action in enumerate(self.actions):
            code_lines.append(f"        # Action {i+1}: {action['type']} at {action['timestamp']}")
            code_lines.extend(self.generate_action_code(action))
            code_lines.append("")
        
        code_lines.extend([
            "        # Wait to see results",
            "        time.sleep(3)",
            "",
            "    except Exception as e:",
            "        print(f'Error: {e}')",
            "    finally:",
            "        # Close browser",
            "        driver.quit()",
            "",
            "if __name__ == '__main__':",
            "    main()"
        ])
        
        return "\n".join(code_lines)
    
    def generate_action_code(self, action):
        """Generate code lines for a specific action"""
        lines = []
        action_type = action['type']
        selector = action.get('selector', '')
        
        # Convert selector to By locator
        by_locator = self.selector_to_by(selector)
        
        if action_type == 'navigate':
            lines.append(f"        driver.get('{action['url']}')")
            lines.append("        wait.until(EC.presence_of_element_located((By.TAG_NAME, 'body')))")
            
        elif action_type == 'type_text':
            lines.append(f"        element = wait.until(EC.element_to_be_clickable({by_locator}))")
            lines.append("        element.clear()")
            lines.append(f"        element.send_keys('{self.escape_string(action['value'])}')")
            
        elif action_type == 'keypress':
            lines.append(f"        element = wait.until(EC.element_to_be_clickable({by_locator}))")
            key = action['key']
            modifiers = action.get('modifiers', {})
            
            # Handle special keys
            if key == 'Enter':
                lines.append("        element.send_keys(Keys.RETURN)")
            elif key == 'Tab':
                lines.append("        element.send_keys(Keys.TAB)")
            elif key == 'Escape':
                lines.append("        element.send_keys(Keys.ESCAPE)")
            elif key == 'Backspace':
                lines.append("        element.send_keys(Keys.BACKSPACE)")
            elif key == 'Delete':
                lines.append("        element.send_keys(Keys.DELETE)")
            elif key.startswith('Arrow'):
                arrow_key = key.replace('Arrow', '').upper()
                lines.append(f"        element.send_keys(Keys.ARROW_{arrow_key})")
            else:
                # Handle modifier combinations
                key_combination = []
                if modifiers.get('ctrl'): key_combination.append("Keys.CONTROL")
                if modifiers.get('shift'): key_combination.append("Keys.SHIFT")
                if modifiers.get('alt'): key_combination.append("Keys.ALT")
                if modifiers.get('meta'): key_combination.append("Keys.META")
                
                if key_combination:
                    key_combination.append(f"'{key}'")
                    lines.append(f"        element.send_keys({', '.join(key_combination)})")
                else:
                    lines.append(f"        element.send_keys('{self.escape_string(key)}')")
            
        elif action_type in ['click_button', 'click_link', 'click_element', 'click_submit']:
            lines.append(f"        element = wait.until(EC.element_to_be_clickable({by_locator}))")
            lines.append("        element.click()")
            
        elif action_type in ['click_checkbox', 'click_radio']:
            lines.append(f"        element = wait.until(EC.element_to_be_clickable({by_locator}))")
            if action.get('checked') is not None:
                lines.append(f"        if element.is_selected() != {action['checked']}:")
                lines.append("            element.click()")
            else:
                lines.append("        element.click()")
                
        elif action_type == 'select_option':
            lines.append(f"        select_element = wait.until(EC.presence_of_element_located({by_locator}))")
            lines.append("        select = Select(select_element)")
            if action.get('value'):
                lines.append(f"        select.select_by_value('{self.escape_string(action['value'])}')")
            else:
                lines.append(f"        select.select_by_visible_text('{self.escape_string(action['text'])}')")
                
        elif action_type in ['submit_form', 'form_submit']:
            lines.append(f"        form = wait.until(EC.presence_of_element_located({by_locator}))")
            lines.append("        form.submit()")
        
        # Add a small wait after each action
        lines.append("        time.sleep(0.5)")
        
        return lines
    
    def selector_to_by(self, selector):
        """Convert CSS selector to Selenium By locator"""
        if selector.startswith('#'):
            return f"(By.ID, '{selector[1:]}')"
        elif selector.startswith('.'):
            return f"(By.CLASS_NAME, '{selector[1:]}')"
        elif selector.startswith('[') and '=' in selector:
            # Parse attribute selector like [name='username']
            import re
            match = re.match(r'\[(\w+)=\'([^\']+)\'\]', selector) or re.match(r'\[(\w+)="([^"]+)"\]', selector)
            if match:
                attr, value = match.groups()
                if attr == 'name':
                    return f"(By.NAME, '{value}')"
                else:
                    return f"(By.CSS_SELECTOR, '{selector}')"
        elif ':nth-of-type' in selector:
            return f"(By.CSS_SELECTOR, '{selector}')"
        else:
            return f"(By.TAG_NAME, '{selector}')"
    
    def escape_string(self, text):
        """Escape special characters in strings"""
        return text.replace("'", "\\'").replace('"', '\\"')
    
    def is_duplicate_input(self, selector, value):
        """Check if this input is a duplicate of the last action"""
        if not self.actions:
            return False
            
        last_action = self.actions[-1]
        return (last_action.get('type') == 'type_text' and 
                last_action.get('selector') == selector and 
                last_action.get('value') == value)
    
    def clear_actions(self):
        """Clear all recorded actions"""
        self.actions = []
        self.update_actions_display()
        self.update_code_display()
        self.update_status("All actions cleared")
    
    def save_code(self):
        """Save generated code to a file"""
        code = self.generate_python_code()
        
        filename = filedialog.asksaveasfilename(
            defaultextension=".py",
            filetypes=[("Python files", "*.py"), ("All files", "*.*")],
            title="Save Selenium Code"
        )
        
        if filename:
            try:
                with open(filename, 'w', encoding='utf-8') as f:
                    f.write(code)
                self.update_status(f"Code saved to: {filename}")
                messagebox.showinfo("Success", f"Code saved successfully to:\n{filename}")
            except Exception as e:
                messagebox.showerror("Save Error", f"Failed to save file:\n{str(e)}")
    
    def update_status(self, message):
        """Update the status label"""
        self.status_var.set(message)
        print(f"Status: {message}")  # Also print to console
    
    def run(self):
        """Start the GUI application"""
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.root.mainloop()
    
    def on_closing(self):
        """Handle application closing"""
        if self.driver:
            self.close_browser()
        self.root.destroy()

def check_dependencies():
    """Check if required dependencies are installed"""
    try:
        import selenium
        print(f"Selenium version: {selenium.__version__}")
    except ImportError:
        print("Selenium not found. Installing...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "selenium"])
    
    # Check if ChromeDriver is available
    try:
        from selenium import webdriver
        driver = webdriver.Chrome()
        driver.quit()
        print("ChromeDriver is available")
    except Exception as e:
        print(f"ChromeDriver issue: {e}")
        print("Please install ChromeDriver and ensure it's in your PATH")
        print("Download from: https://chromedriver.chromium.org/")

if __name__ == "__main__":
    print("🎭 Selenium WebDriver Interaction Recorder")
    print("=" * 50)
    
    # Check dependencies
    print("Checking dependencies...")
    check_dependencies()
    
    print("\nStarting application...")
    print("This tool will:")
    print("1. Launch a real Chrome browser controlled by Selenium")
    print("2. Record your interactions with web pages")
    print("3. Generate Python Selenium code for automation")
    
    try:
        app = SeleniumRecorder()
        app.run()
    except KeyboardInterrupt:
        print("\nApplication interrupted by user")
    except Exception as e:
        print(f"Application error: {e}")
        import traceback
        traceback.print_exc()