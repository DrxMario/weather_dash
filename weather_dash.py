#!/usr/bin/env python3
"""
Weather Dashboard
"""

import requests
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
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
        # Display dimensions (will be set by inky display)
        self.width = None
        self.height = None
        
        # Colors (adjust based on your inky display type)
        self.bg_color = "white"
        self.text_color = "black"
        self.accent_color = "yellow"  # For highlights/warnings
        
        # Fonts (adjust paths as needed for your system)
        self.title_font_size = 16
        self.header_font_size = 14
        self.body_font_size = 12
        self.small_font_size = 10
        
        # Layout settings
        self.margin = 10
        self.line_spacing = 5
        self.section_spacing = 15


class WeatherDataProcessor:
    """Processes weather DataFrame for display"""
    
    @staticmethod
    def process_forecast_data(df):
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
            'forecast': []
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
                fc_data = { 
                    'time': row.get('Time', 'Time'),
                    'temp': row.get('Temperature (F)', 'Temp'),
                    'feels_like': row.get('Feels Like (F)', 'Temp Feel'),
                    'condition': row.get('Weather', 'Condition')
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
        
    def get_font(self, size):
        """Get font of specified size with fallback"""
        try:
            # Try to load a nice font (adjust path as needed)
            return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size)
        except:
            try:
                return ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", size)
            except:
                return ImageFont.load_default()
    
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
        
        # Current temperature
        temp_text = f"Current: {temp}°F (feels like {feel})"
        self.draw.text((self.config.margin, y_pos), temp_text, 
                        fill=self.config.text_color, font=font)
        bbox = self.draw.textbbox((0, 0), temp_text, font=font)
        y_pos += bbox[3] - bbox[1] + self.config.line_spacing
    
        # Current condition
        condition_text = f"{condition}, {humidity} humidity, {high}°F/{low}°F"
        wrapped_condition = textwrap.fill(condition_text, width=30)
        for line in wrapped_condition.split('\n'):
            self.draw.text((self.config.margin, y_pos), line, 
                            fill=self.config.text_color, font=font)
            bbox = self.draw.textbbox((0, 0), line, font=font)
            y_pos += bbox[3] - bbox[1] + self.config.line_spacing
        
        return y_pos + self.config.section_spacing
    
    def draw_forecast(self, forecast, y_pos):
        """Draw forecast information"""
        if not forecast:
            return y_pos
            
        font = self.get_font(self.config.body_font_size)
        small_font = self.get_font(self.config.small_font_size)
        
        # Forecast header
        header_text = "Forecast:"
        self.draw.text((self.config.margin, y_pos), header_text, 
                      fill=self.config.accent_color, font=font)
        bbox = self.draw.textbbox((0, 0), header_text, font=font)
        y_pos += bbox[3] - bbox[1] + self.config.line_spacing
        
        # Draw each forecast timepoint
        for tp in forecast:
            if y_pos > self.config.height - 30:  # Leave space for footer
                break
                
            # Format date
            time_str = str(tp.get('time', 'Unknown'))
            if len(time_str) > 10:
                time_str = time_str[:10]
                
            # Create forecast line
            temp = tp.get('temp', 'N/A')
            condition = tp.get('condition', 'Unknown')

            temp_str = f"{temp}°F"
            forecast_line = f"{time_str}: {temp_str} - {condition}"
            
            # Wrap text if too long
            wrapped_forecast = textwrap.fill(forecast_line, width=35)
            for line in wrapped_forecast.split('\n'):
                self.draw.text((self.config.margin + 10, y_pos), line, 
                              fill=self.config.text_color, font=small_font)
                bbox = self.draw.textbbox((0, 0), line, font=small_font)
                y_pos += bbox[3] - bbox[1] + self.config.line_spacing
        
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
        'Humidity': [],
        'Temperature (F)': [],
        'Feels Like (F)': [],
        'Temperature (C)': []
    }

    # Format the current weather
    weather_dict['Time'].append('Current')
    weather_dict['Weather'].append(current_data['weather'][0]['description'])
    weather_dict['Humidity'].append(current_data['main']['humidity'])
    weather_dict['Temperature (F)'].append(current_data['main']['temp'])
    weather_dict['Feels Like (F)'].append(current_data['main']['feels_like'])
    weather_dict['Temperature (C)'].append((current_data['main']['temp']- 32) * 5.0/9.0 )
    
    # Loop through the hourly forecast
    for entry in future_data['list']:
        time = entry['dt_txt']
        weather_type = entry['weather'][0]['description']  
        temp_fahrenheit = entry['main']['temp']
        curr_humidity = entry['main']['humidity']
        temp_feel = entry['main']['feels_like']
        temp_celsius = (temp_fahrenheit - 32) * 5.0/9.0 
        
        weather_dict['Time'].append(time)
        weather_dict['Weather'].append(weather_type)
        weather_dict['Humidity'].append(curr_humidity)
        weather_dict['Temperature (F)'].append(temp_fahrenheit)
        weather_dict['Feels Like (F)'].append(temp_feel)
        weather_dict['Temperature (C)'].append(temp_celsius)
    
    # Shape into df
    df = pd.DataFrame(weather_dict).set_index('Time')
    
    return df


def main():
    """Main function to run the weather display"""
    import sys
    
    # Check for test mode
    test_mode = '--test' in sys.argv or '--local' in sys.argv


    # Initialize the display manager
    if test_mode:
        display_manager = WeatherDisplayManager(test_mode=True, test_width=400, test_height=300)
        logger.info("Running in TEST MODE - will save image file instead of using Inky display")
    else:
        display_manager = WeatherDisplayManager()
    
    # Initialize the display
    if not display_manager.initialize_display():
        logger.error("Failed to initialize display. Exiting.")
        return
    
    try:
        # Get weather forecast data
        logger.info("Fetching weather forecast...")
        zip_code = '60614'
        api_key = os.getenv('OPENWEATHERMAP_API_KEY')
        weather_data = get_weather_forecast(zip_code, api_key)
        
        if weather_data is None or weather_data.empty:
            logger.error("No weather data available")
            return
        
        # Update the display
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
                logger.info(f"Test completed! Check {filename} to see your weather display")
        else:
            success = display_manager.update_display(weather_data)
            
            if success:
                logger.info("Weather display updated successfully!")
            else:
                logger.error("Failed to update weather display")
            
    except Exception as e:
        logger.error(f"Error in main execution: {e}")


def run_test(width = 400, height = 300):
    """Test function without attached display"""

    zip_code = '60614'
    api_key = os.getenv('OPENWEATHERMAP_API_KEY')
    weather_data = get_weather_forecast(zip_code, api_key)
    
    logger.info(f"Generating test display... ({width}x{height})")
    
    display_manager = WeatherDisplayManager(test_mode=True, test_width=width, test_height=height)
    display_manager.initialize_display()
    
    filename = f"weather_display_{width}x{height}.png"
    success = display_manager.update_display(weather_data, filename)
    
    if success:
        logger.info(f"Generated {filename}")
    else:
        logger.error(f"Failed to generate {filename}")


if __name__ == "__main__":
    import sys
    
    if '--test' in sys.argv:
        run_test()
    else:
        main()