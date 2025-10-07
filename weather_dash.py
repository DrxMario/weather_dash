#!/usr/bin/env python3
"""
Weather Dashboard
"""

import requests
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
from io import BytesIO
from inky.auto import auto
import textwrap
from datetime import datetime
import logging
import os

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class WeatherDisplayConfig:
    """Configuration class for customizable display settings"""
    
    def __init__(self):
        # Display dimensions
        self.width = None
        self.height = None
        
        # Colors
        self.bg_color = "white"
        self.text_color = "black"
        self.accent_color = "yellow"
        
        # Fonts
        self.title_font_size = 16
        self.header_font_size = 14
        self.body_font_size = 12
        self.small_font_size = 10
        
        # Layout settings
        self.margin = 10
        self.padding = 5
        self.line_spacing = 5
        self.forecast_margin = 20
        self.section_spacing = 35


class WeatherDataProcessor:
    """Processes weather DataFrame for display"""
    
    @staticmethod
    def process_forecast_data(df, max_rows = 6):
        """
        Process the weather forecast DataFrame
        """
        if df is None or df.empty:
            return None
        
        processed = {
            'current_temp': None,
            'feels_like': None,
            'current_condition': None,
            'current_humidity': None,
            'high': None,
            'low': None,
            'icon': None,
            'forecast': [],
        }
        
        try:
            forecast_high = df['Temperature (F)'].max()
            forecast_low = df['Temperature (F)'].min()

            # Split current and forecast
            curr_df = df.query('Time == "Current"')
            fore_df = df.query('Time != "Current"')

            processed['current_temp'] = curr_df['Temperature (F)'].values[0]
            processed['feels_like'] = curr_df['Feels Like (F)'].values[0]
            processed['current_condition'] = curr_df['Weather'].values[0]
            processed['current_humidity'] = curr_df['Humidity'].values[0]
            processed['high'] = forecast_high
            processed['low'] = forecast_low
            
            # Process forecast
            for idx, row in fore_df.reset_index().iterrows(): # 24 hr forecast in 3 hr chunks
                if idx >= max_rows:
                    continue
                fc_data = { 
                    'time': row.get('Time', 'Time'),
                    'temp': row.get('Temperature (F)', 'Temp'),
                    'feels_like': row.get('Feels Like (F)', 'Temp Feel'),
                    'condition': row.get('Weather', 'Condition'),
                    'icon': row.get('Icon', '10d@4x')
                }
                processed['forecast'].append(fc_data)
                
        except Exception as e:
            logger.error(f"Error processing weather data: {e}")
            
        return processed


class WeatherDisplayRenderer:
    """Handles the visual rendering of weather data"""
    
    def __init__(self, config):
        self.config = config
        self.image = None
        self.draw = None
        
    def create_canvas(self, width, height):
        """Create a new image canvas"""
        self.config.width = width
        self.config.height = height
        self.image = Image.new("RGB", (width, height), self.config.bg_color)
        self.draw = ImageDraw.Draw(self.image)
        
    def get_font(self, size, google_font='Inter'):
        """
        Get font of specified size with Google Fonts support
        
        Args:
            size: Font size in points
            google_font: Google Font name
        """
        font_path = self._get_google_font(google_font)
        if font_path:
            try:
                return ImageFont.truetype(font_path, size)
            except Exception as e:
                logger.warning(f"Failed to load Google Font {google_font}: {e}")
        
        # Fallback to default
        return ImageFont.load_default()

    def _get_google_font(self, font_name, weight=500):
        """
        Download a Google Font and cache it locally
        
        Args:
            font_name: Name of the Google Font (e.g., "Roboto", "Open Sans")
            weight: Font weight (100-900, default 400 for regular)
        
        Returns:
            Path to the downloaded font file, or None if download fails
        """
        import os
        import requests
        from pathlib import Path
        
        # Create fonts cache directory
        cache_dir = Path.home() / '.weather_display_fonts'
        cache_dir.mkdir(exist_ok=True)
        
        # Sanitize font name for filename
        safe_font_name = font_name.replace(' ', '_')
        font_file = cache_dir / f"{safe_font_name}_{weight}.ttf"
        
        # Return cached font if it exists
        if font_file.exists():
            return str(font_file)
        
        try:
            # Google Fonts API endpoint
            # This uses a direct download approach
            font_name_url = font_name.replace(' ', '+')
            
            # Get font CSS from Google Fonts
            css_url = f"https://fonts.googleapis.com/css2?family={font_name_url}:wght@{weight}&display=swap"
            
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            
            response = requests.get(css_url, headers=headers, timeout=10)
            response.raise_for_status()
            
            # Parse the CSS to find the .ttf URL
            css_content = response.text
            
            # Extract TTF URL from CSS (look for url() with .ttf)
            import re
            ttf_match = re.search(r'url\((https://[^)]+\.ttf)\)', css_content)
            
            if not ttf_match:
                logger.warning(f"Could not find TTF URL for {font_name}")
                return None
            
            ttf_url = ttf_match.group(1)
            
            # Download the font file
            logger.info(f"Downloading Google Font: {font_name} (weight {weight})...")
            font_response = requests.get(ttf_url, timeout=10)
            font_response.raise_for_status()
            
            # Save to cache
            font_file.write_bytes(font_response.content)
            logger.info(f"Cached Google Font at {font_file}")
            
            return str(font_file)
            
        except Exception as e:
            logger.error(f"Failed to download Google Font {font_name}: {e}")
            return None
    
    def draw_title(self, text, y_pos=None):
        """Draw the main title"""
        if y_pos is None:
            y_pos = self.config.margin
            
        font = self.get_font(self.config.title_font_size)
        bbox = self.draw.textbbox((0, 0), text, font=font)
        text_width = bbox[2] - bbox[0]
        x_pos = (self.config.width - text_width) // 2
        
        self.draw.text((x_pos, y_pos), text, fill=self.config.text_color, font=font)
        return y_pos + bbox[3] - bbox[1] + self.config.section_spacing
    
    def draw_current_weather(self, temp, feel, condition, humidity, high, low, y_pos):
        """Draw current weather information"""
        font = self.get_font(self.config.header_font_size)

        # Layout vars
        x_0 = self.config.margin
        x_end = self.config.width - self.config.margin
        y_0 = y_pos
        x_0_text = x_0 + self.config.padding
        
        # Current temperature
        temp_text = f"Current: {temp}°F (feels like {feel})"
        self.draw.text(
            (x_0_text, y_pos), 
            temp_text,
            fill=self.config.text_color, 
            font=font
        )
        bbox = self.draw.textbbox((0, 0), temp_text, font=font)
        y_pos += bbox[3] - bbox[1] + self.config.line_spacing
    
        # Current condition
        condition_text = f"{condition}, {humidity}% humidity, {high}°F/{low}°F"
        wrapped_condition = textwrap.fill(condition_text, width=30)
        for line in wrapped_condition.split('\n'):
            self.draw.text((x_0_text, y_pos), line, 
                            fill=self.config.text_color, font=font)
            bbox = self.draw.textbbox((0, 0), line, font=font)
            y_pos += bbox[3] - bbox[1] + self.config.line_spacing


        # Draw border
        self.draw.rounded_rectangle(
            [x_0, y_0, x_end, y_pos], 
            radius = 3, 
            outline = self.config.text_color
        )
        
        return y_pos + self.config.section_spacing
    
    def draw_weather_icon(self, x, y, icon_str='10d@4x', size=50):
        """Draw a weather icon from URL at the specified position"""
        try:
            url = f'https://openweathermap.org/img/wn/{icon_str}.png'
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            
            icon = Image.open(BytesIO(response.content))
            icon = icon.resize((size, size), Image.LANCZOS)
            
            # Convert for e-ink display
            if self.image.mode in ['L', '1']:
                icon = icon.convert(self.image.mode)
            elif icon.mode == 'RGBA':
                background = Image.new('RGB', icon.size, (255, 255, 255))
                background.paste(icon, mask=icon.split()[3])
                icon = background
            
            self.image.paste(icon, (x, y))
            return size
        except Exception as e:
            logger.error(f"Failed to load weather icon: {e}")
            return 0
    
    def draw_forecast(self, forecast, y_pos):
        """Draw forecast information"""
        if not forecast:
            return y_pos
            
        font = self.get_font(self.config.body_font_size)
        small_font = self.get_font(self.config.small_font_size)
        
        # # Forecast header
        # header_text = "Forecast:"
        # self.draw.text((self.config.margin, y_pos), header_text, 
        #               fill=self.config.accent_color, font=font)
        # bbox = self.draw.textbbox((0, 0), header_text, font=font)
        # y_pos += bbox[3] - bbox[1] + self.config.line_spacing
        
        
        # Init position and draw each forecast timepoint
        row_y_pos = y_pos 
        x_pos = self.config.margin

        for tp in forecast:
            y_pos = row_y_pos # reset height 
                
            # Format date
            time_str = str(tp.get('time', 'Unknown'))
            time_obj = datetime.strptime(time_str, "%Y-%m-%d %H:%M:%S")
            time_str = time_obj.strftime('%I %p')
                
            # Create forecast line
            temp = tp.get('temp', 'N/A')
            condition = tp.get('condition', 'Unknown')
            condition = textwrap.fill(condition, width=10)
            temp_str = f"{temp}°F"

            forecast_line = f"{time_str}\n{temp_str}\n{condition}"

            # Draw forecast icon
            y_pos += self.draw_weather_icon(
                x_pos, 
                y_pos, 
                icon_str = tp.get('icon', '10d@4x'), 
                size = 50
            )
            
            # Draw forecast text
            max_width = 0
            for line in forecast_line.split('\n'):
                self.draw.text((x_pos, y_pos), line, 
                              fill=self.config.text_color, font=small_font)
                bbox = self.draw.textbbox((0, 0), line, font=small_font)
                y_pos += bbox[3] - bbox[1] + self.config.line_spacing
                max_width = max(max_width, bbox[2] - bbox[0] + self.config.forecast_margin)
            x_pos += max_width
        
        return y_pos
    
    def draw_footer(self):
        """Draw footer with timestamp"""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        footer_text = f"Updated: {timestamp}"
        
        font = self.get_font(self.config.small_font_size)
        bbox = self.draw.textbbox((0, 0), footer_text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
        
        x_pos = (self.config.width - text_width) // 2
        y_pos = self.config.height - text_height - self.config.margin
        
        self.draw.text((x_pos, y_pos), footer_text, 
                      fill=self.config.text_color, font=font)
    
    def get_image(self):
        """Return the rendered image"""
        return self.image


class WeatherDisplayManager:
    """Main manager class that coordinates the display system"""
    
    def __init__(self, test_mode=False, test_width=250, test_height=122):
        self.config = WeatherDisplayConfig()
        self.processor = WeatherDataProcessor()
        self.renderer = WeatherDisplayRenderer(self.config)
        self.inky_display = None
        self.test_mode = test_mode
        self.test_width = test_width
        self.test_height = test_height
        
    def initialize_display(self):
        """Initialize the display"""
        if self.test_mode:
            logger.info(f"Running in test mode with {self.test_width}x{self.test_height} canvas")
            return True
        
        try:
            self.inky_display = auto(ask_user=True, verbose=True)
            logger.info(f"Initialized {self.inky_display.width}x{self.inky_display.height} display")
            return True
        except Exception as e:
            logger.error(f"Failed to initialize display: {e}")
            return False
    
    def update_display(self, weather_df, output_file=None):
        """Main method to update the display with weather data"""
        try:
            # Process the weather data
            weather_data = self.processor.process_forecast_data(weather_df)
            
            if weather_data is None:
                logger.warning("No weather data to display")
                return False
            
            # Create canvas
            if self.test_mode:
                width, height = self.test_width, self.test_height
            else:
                width, height = self.inky_display.width, self.inky_display.height
                
            self.renderer.create_canvas(width, height)
            
            # Render the display
            y_position = self.renderer.draw_title("Weather Forecast")
            
            y_position = self.renderer.draw_current_weather(
                temp = weather_data['current_temp'], 
                feel = weather_data['feels_like'], 
                condition = weather_data['current_condition'],
                humidity = weather_data['current_humidity'], 
                high = weather_data['high'], 
                low = weather_data['low'],
                y_pos = y_position
            )
            
            y_position = self.renderer.draw_forecast(
                weather_data['forecast'],
                y_position
            )
            
            self.renderer.draw_footer()
            
            # Get the rendered image
            image = self.renderer.get_image()
            
            if self.test_mode:
                # Save to file in test mode
                filename = output_file or "weather_display_test.png"
                image.save(filename)
                logger.info(f"Test display saved as {filename}")
            else:
                # Display on Inky
                self.inky_display.set_image(image)
                self.inky_display.show()
                logger.info("Display updated successfully")
            
            return True
            
        except Exception as e:
            logger.error(f"Error updating display: {e}")
            return False


def get_weather_forecast(zip_code, api_key):
    """Use the openweathermap API to get current and forecasted weather"""

    # Get current weather
    url = f'http://api.openweathermap.org/data/2.5/weather?zip={zip_code},us&units=imperial&appid={api_key}'
    res = requests.get(url)
    if res.status_code != 200:
        raise Exception(f"Error fetching data from API: {res.status_code}")
    current_data = res.json()
    # Get forecast
    url = f'http://api.openweathermap.org/data/2.5/forecast/?zip={zip_code},us&units=imperial&cnt=9&appid={api_key}'
    res = requests.get(url)
    if res.status_code != 200:
        raise Exception(f"Error fetching data from API: {res.status_code}")
    future_data = res.json()
    
    # Store data 
    weather_dict = {
        'Time': [],
        'Weather': [],
        'Icon': [],
        'Humidity': [],
        'Temperature (F)': [],
        'Feels Like (F)': [],
        'Temperature (C)': []
    }

    # Format the current weather
    weather_dict['Time'].append('Current')
    weather_dict['Weather'].append(current_data['weather'][0]['main'])
    weather_dict['Icon'].append(current_data['weather'][0]['icon'])
    weather_dict['Humidity'].append(current_data['main']['humidity'])
    weather_dict['Temperature (F)'].append(round(current_data['main']['temp']))
    weather_dict['Feels Like (F)'].append(round(current_data['main']['feels_like']))
    weather_dict['Temperature (C)'].append(round((current_data['main']['temp']- 32) * 5.0/9.0 ))
    
    # Loop through the hourly forecast
    for entry in future_data['list']:
        
        weather_dict['Time'].append( entry['dt_txt'])
        weather_dict['Weather'].append(entry['weather'][0]['main'])
        weather_dict['Icon'].append(entry['weather'][0]['icon'])
        weather_dict['Humidity'].append(entry['main']['humidity'])
        weather_dict['Temperature (F)'].append(round(entry['main']['temp']))
        weather_dict['Feels Like (F)'].append(round(entry['main']['feels_like']))
        weather_dict['Temperature (C)'].append(round((entry['main']['temp'] -32 )* 5.0/9.0 ))
    
    # Shape into df
    df = pd.DataFrame(weather_dict).set_index('Time')
    
    return df


def main():
    """Main function to run the weather display"""
    import sys
    import time
    import signal
    
    # Check for different modes
    test_mode = '--test' in sys.argv or '--local' in sys.argv
    loop_mode = '--loop' in sys.argv

    # Get update interval (default 15 minutes)
    update_interval = 15 * 60
    if '--interval' in sys.argv:
        try:
            interval_index = sys.argv.index('--interval') + 1
            if interval_index < len(sys.argv):
                update_interval = int(sys.argv[interval_index]) * 60
        except (ValueError, IndexError):
            logger.warning("Invalid interval specified, using default 15 minutes")


    # Initialize the display manager
    if test_mode:
        display_manager = WeatherDisplayManager(test_mode=True, test_width=400, test_height=300)
        logger.info("Running in test mode - will save image file")
    else:
        display_manager = WeatherDisplayManager()
    
    # Initialize the display
    if not display_manager.initialize_display():
        logger.error("Failed to initialize display. Exiting.")
        return
    
    # Setup graceful shutdown handler
    shutdown_flag = {'stop': False}
    
    def signal_handler(signum, frame):
        logger.info("Shutdown signal received. Stopping...")
        shutdown_flag['stop'] = True
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Main update loop
    update_count = 0
    
    try:
        while not shutdown_flag['stop']:
            update_count += 1

            try:
                # Get weather forecast data
                logger.info("Fetching weather forecast...")
                zip_code = '60614'
                api_key = os.getenv('OPENWEATHERMAP_API_KEY')
                weather_data = get_weather_forecast(zip_code, api_key)
                
                if weather_data is None or weather_data.empty:
                    logger.error("No weather data available")
                    if not loop_mode:
                        return
                else:
                    # Update the display
                    logger.error("Updating display...")

                    if test_mode:
                        # In test mode, you can specify a custom filename
                        output_file = None
                        if '--output' in sys.argv:
                            try:
                                output_index = sys.argv.index('--output') + 1
                                if output_index < len(sys.argv):
                                    output_file = sys.argv[output_index]
                            except (ValueError, IndexError):
                                pass
                
                        success = display_manager.update_display(weather_data, output_file)
                    
                        if success:
                            filename = output_file or "weather_display_test.png"
                            logger.info(f"Test display saved as {filename}")
                    else:
                        success = display_manager.update_display(weather_data)
                
                        if success:
                            logger.info("Weather display updated successfully!")
                    if not success:
                        logger.error("Failed to update weather display")

            except Exception as e:
                logger.error(f"Error in update cycle: {e}")
                if not loop_mode:
                    raise
                
            # If not in loop mode, exit after first update
            if not loop_mode:
                break
                
            # Wait for next update interval
            if not shutdown_flag['stop']:
                logger.info(f"Next update in {update_interval // 60} minutes. Press Ctrl+C to stop.")
                
                # Sleep in smaller chunks to be responsive to shutdown signal
                sleep_remaining = update_interval
                while sleep_remaining > 0 and not shutdown_flag['stop']:
                    sleep_time = min(5, sleep_remaining)  # Check every 5 seconds
                    time.sleep(sleep_time)
                    sleep_remaining -= sleep_time
            
        logger.info(f"Display updates completed. Total updates: {update_count}")
                        
    except KeyboardInterrupt:
        logger.info("Interrupted by user. Shutting down...")
    except Exception as e:
        logger.error(f"Fatal error in main execution: {e}")
        raise

if __name__ == "__main__":
    main()