import joblib
import sys
import json

# Dictionary to map city names to their model filenames
city_models = {
    "nyc": "nyc_temperature_forecasting_model.pkl",
    "chicago": "chicago_temperature_forecasting_model.pkl",
    "dallas": "dallas_temperature_forecasting_model.pkl",
    "los-angeles": "los-angeles_temperature_forecasting_model.pkl",
    "miami": "miami_temperature_forecasting_model.pkl",
    "seattle": "seattle_temperature_forecasting_model.pkl",
    "denver": "denver_temperature_forecasting_model.pkl",
    "boston": "boston_temperature_forecasting_model.pkl",
    "london": "london_temperature_forecasting_model.pkl",
    "paris": "paris_temperature_forecasting_model.pkl",
    "berlin": "berlin_temperature_forecasting_model.pkl",
    "madrid": "madrid_temperature_forecasting_model.pkl",
    "rome": "rome_temperature_forecasting_model.pkl",
    "seoul": "seoul_temperature_forecasting_model.pkl",
    "tokyo": "tokyo_temperature_forecasting_model.pkl",
    "beijing": "beijing_temperature_forecasting_model.pkl",
    "shanghai": "shanghai_temperature_forecasting_model.pkl",
    "hong-kong": "hong-kong_temperature_forecasting_model.pkl",
    "ankara": "ankara_temperature_forecasting_model.pkl",
    "istanbul": "istanbul_temperature_forecasting_model.pkl",
    "dubai": "dubai_temperature_forecasting_model.pkl",
    "sydney": "sydney_temperature_forecasting_model.pkl",
    "melbourne": "melbourne_temperature_forecasting_model.pkl",
}

# Function to load the model for the given city
def load_model(city_name):
    if city_name in city_models:
        model_filename = city_models[city_name]
        model = joblib.load(f"/root/sniper-bot/src/models/{model_filename}")
        return model
    else:
        raise ValueError(f"Model for city {city_name} not found!")

# Main function to get input, load model, and predict temperature
def main():
    # Get input from command line (city_name, day_of_year, and month)
    input_data = json.loads(sys.argv[1])  # Example: {"city": "nyc", "day_of_year": 150, "month": 5}
    
    city_name = input_data["city"]
    day_of_year = input_data["day_of_year"]
    month = input_data["month"]
    
    # Load the appropriate model for the given city
    try:
        model = load_model(city_name)
    except ValueError as e:
        print(e)
        return
    
    # Predict the temperature using the model
    prediction = model.predict([[day_of_year, month]])
    
    # Output the prediction
    print(prediction[0])

if __name__ == "__main__":
    main()
