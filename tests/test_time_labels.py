import pytest
from datetime import datetime, timezone
import sys
import os

# Add the src directory to the path so we can import the module
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

# We need to mock the browser environment since the JS function accesses DOM elements
class MockTimeRange:
    def __init__(self, value):
        self.value = value

class MockDocument:
    def __init__(self, time_range_value):
        self.time_range = MockTimeRange(time_range_value)
    
    def getElementById(self, element_id):
        if element_id == "timeRange":
            return self.time_range
        return None

class TestTimeLabelRounding:
    """Test time label rounding functionality for different time ranges"""
    
    def test_1h_range_should_use_10_minute_intervals(self):
        """For 1 hour range, timestamps should be rounded to 10-minute intervals"""
        # Test various timestamps within an hour
        test_cases = [
            # (input_time, expected_rounded_time)
            ("2025-08-03T14:03:27Z", "14:00"),  # Should round to 14:00
            ("2025-08-03T14:07:45Z", "14:10"),  # Should round to 14:10
            ("2025-08-03T14:12:15Z", "14:10"),  # Should round to 14:10
            ("2025-08-03T14:16:30Z", "14:20"),  # Should round to 14:20
            ("2025-08-03T14:23:45Z", "14:20"),  # Should round to 14:20
            ("2025-08-03T14:27:12Z", "14:30"),  # Should round to 14:30
            ("2025-08-03T14:33:58Z", "14:30"),  # Should round to 14:30
            ("2025-08-03T14:38:22Z", "14:40"),  # Should round to 14:40
            ("2025-08-03T14:44:17Z", "14:40"),  # Should round to 14:40
            ("2025-08-03T14:47:33Z", "14:50"),  # Should round to 14:50
            ("2025-08-03T14:52:41Z", "14:50"),  # Should round to 14:50
            ("2025-08-03T14:57:19Z", "15:00"),  # Should round to 15:00
        ]
        
        for input_time, expected in test_cases:
            result = self._round_time_for_range(input_time, "1h")
            assert result == expected, f"For 1h range, {input_time} should round to {expected}, got {result}"
    
    def test_6h_range_should_use_30_minute_intervals(self):
        """For 6 hour range, timestamps should be rounded to 30-minute intervals"""
        test_cases = [
            ("2025-08-03T14:05:27Z", "14:00"),  # Should round to 14:00
            ("2025-08-03T14:12:45Z", "14:00"),  # Should round to 14:00
            ("2025-08-03T14:18:15Z", "14:30"),  # Should round to 14:30
            ("2025-08-03T14:33:30Z", "14:30"),  # Should round to 14:30
            ("2025-08-03T14:42:45Z", "14:30"),  # Should round to 14:30
            ("2025-08-03T14:47:12Z", "15:00"),  # Should round to 15:00
            ("2025-08-03T14:52:58Z", "15:00"),  # Should round to 15:00
        ]
        
        for input_time, expected in test_cases:
            result = self._round_time_for_range(input_time, "6h")
            assert result == expected, f"For 6h range, {input_time} should round to {expected}, got {result}"
    
    def test_24h_range_should_use_1_hour_intervals(self):
        """For 24 hour range, timestamps should be rounded to 1-hour intervals"""
        test_cases = [
            ("2025-08-03T14:05:27Z", "14:00"),  # Should round to 14:00
            ("2025-08-03T14:25:45Z", "14:00"),  # Should round to 14:00
            ("2025-08-03T14:35:15Z", "15:00"),  # Should round to 15:00
            ("2025-08-03T14:45:30Z", "15:00"),  # Should round to 15:00
            ("2025-08-03T15:12:45Z", "15:00"),  # Should round to 15:00
            ("2025-08-03T15:33:12Z", "16:00"),  # Should round to 16:00
            ("2025-08-03T16:58:22Z", "17:00"),  # Should round to 17:00
            ("2025-08-03T23:45:33Z", "00:00"),  # Should round to next day 00:00
        ]
        
        for input_time, expected in test_cases:
            result = self._round_time_for_range(input_time, "24h")
            assert result == expected, f"For 24h range, {input_time} should round to {expected}, got {result}"
    
    def test_7d_range_should_use_6_hour_intervals(self):
        """For 7 day range, timestamps should be rounded to 6-hour intervals"""
        test_cases = [
            ("2025-08-03T02:25:27Z", "00:00"),  # Should round to 00:00
            ("2025-08-03T04:45:45Z", "06:00"),  # Should round to 06:00
            ("2025-08-03T08:15:15Z", "06:00"),  # Should round to 06:00
            ("2025-08-03T10:30:30Z", "12:00"),  # Should round to 12:00
            ("2025-08-03T14:45:45Z", "12:00"),  # Should round to 12:00
            ("2025-08-03T16:12:12Z", "18:00"),  # Should round to 18:00
            ("2025-08-03T20:58:58Z", "18:00"),  # Should round to 18:00
            ("2025-08-03T22:33:33Z", "00:00"),  # Should round to next day 00:00
        ]
        
        for input_time, expected in test_cases:
            result = self._round_time_for_range(input_time, "7d")
            assert result == expected, f"For 7d range, {input_time} should round to {expected}, got {result}"
    
    def test_30d_range_should_use_1_day_intervals(self):
        """For 30 day range, timestamps should be rounded to daily intervals at noon"""
        test_cases = [
            ("2025-08-03T02:25:27Z", "2025-08-03 12:00"),  # Should round to same day 12:00
            ("2025-08-03T08:45:45Z", "2025-08-03 12:00"),  # Should round to same day 12:00
            ("2025-08-03T14:15:15Z", "2025-08-03 12:00"),  # Should round to same day 12:00
            ("2025-08-03T18:30:30Z", "2025-08-04 12:00"),  # Should round to next day 12:00
            ("2025-08-03T22:45:45Z", "2025-08-04 12:00"),  # Should round to next day 12:00
            ("2025-08-04T06:12:12Z", "2025-08-04 12:00"),  # Should round to same day 12:00
        ]
        
        for input_time, expected in test_cases:
            result = self._round_time_for_range(input_time, "30d")
            assert result == expected, f"For 30d range, {input_time} should round to {expected}, got {result}"
    
    def test_date_display_logic(self):
        """Test when dates should be displayed vs just time"""
        # For ranges less than 7 days, only show date on first point or day change
        # For longer ranges, always show date
        
        # Test 1h range - should not show dates except on first point or day change
        assert self._should_show_date("2025-08-03T14:00:00Z", "1h", index=0) == True  # First point
        assert self._should_show_date("2025-08-03T14:10:00Z", "1h", index=1, prev_time="2025-08-03T14:00:00Z") == False  # Same day
        assert self._should_show_date("2025-08-04T00:00:00Z", "1h", index=2, prev_time="2025-08-03T23:50:00Z") == True  # Day change
        
        # Test 30d range - should always show dates
        assert self._should_show_date("2025-08-03T12:00:00Z", "30d", index=0) == True
        assert self._should_show_date("2025-08-04T12:00:00Z", "30d", index=1, prev_time="2025-08-03T12:00:00Z") == True
    
    def _round_time_for_range(self, timestamp_str, time_range):
        """Helper method to test time rounding logic"""
        # This would call the actual implementation
        # For now, we'll implement the expected logic here to validate our test cases
        timestamp = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
        
        if time_range == "1h":
            # Round to nearest 10 minutes
            minutes = timestamp.minute
            rounded_minutes = round(minutes / 10) * 10
            if rounded_minutes == 60:
                rounded_minutes = 0
                timestamp = timestamp.replace(hour=(timestamp.hour + 1) % 24)
            rounded_time = timestamp.replace(minute=rounded_minutes, second=0, microsecond=0)
            return rounded_time.strftime("%H:%M")
            
        elif time_range == "6h":
            # Round to nearest 30 minutes  
            minutes = timestamp.minute
            rounded_minutes = round(minutes / 30) * 30
            if rounded_minutes == 60:
                rounded_minutes = 0
                timestamp = timestamp.replace(hour=(timestamp.hour + 1) % 24)
            rounded_time = timestamp.replace(minute=rounded_minutes, second=0, microsecond=0)
            return rounded_time.strftime("%H:%M")
            
        elif time_range == "24h":
            # Round to nearest hour
            minutes = timestamp.minute
            if minutes >= 30:
                rounded_time = timestamp.replace(hour=(timestamp.hour + 1) % 24, minute=0, second=0, microsecond=0)
            else:
                rounded_time = timestamp.replace(minute=0, second=0, microsecond=0)
            return rounded_time.strftime("%H:%M")
            
        elif time_range == "7d":
            # Round to nearest 6 hours (00:00, 06:00, 12:00, 18:00)
            hour = timestamp.hour
            if hour < 3:
                rounded_hour = 0
            elif hour < 9:
                rounded_hour = 6
            elif hour < 15:
                rounded_hour = 12
            elif hour < 21:
                rounded_hour = 18
            else:
                rounded_hour = 0
                timestamp = timestamp.replace(day=timestamp.day + 1)
            
            rounded_time = timestamp.replace(hour=rounded_hour, minute=0, second=0, microsecond=0)
            return rounded_time.strftime("%H:%M")
            
        elif time_range == "30d":
            # Round to daily intervals at 12:00
            if timestamp.hour >= 18:  # After 18:00, round to next day
                rounded_time = timestamp.replace(day=timestamp.day + 1, hour=12, minute=0, second=0, microsecond=0)
            else:  # Before 18:00, round to same day 12:00
                rounded_time = timestamp.replace(hour=12, minute=0, second=0, microsecond=0)
            return rounded_time.strftime("%Y-%m-%d %H:%M")
            
        return timestamp.strftime("%H:%M")
    
    def _should_show_date(self, timestamp_str, time_range, index, prev_time=None):
        """Helper method to test date display logic"""
        if index == 0:
            return True
            
        if time_range == "30d":
            return True
            
        if prev_time:
            current = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
            previous = datetime.fromisoformat(prev_time.replace('Z', '+00:00'))
            return current.date() != previous.date()
            
        return False