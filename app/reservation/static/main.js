
document.addEventListener("DOMContentLoaded", function () {

    // Set the earliest selectable departure date to today.
    const dateInput = document.getElementById("travel-date");

    if (dateInput) {
        const today = new Date();
        const localDate = [
            today.getFullYear(),
            String(today.getMonth() + 1).padStart(2, "0"),
            String(today.getDate()).padStart(2, "0")
        ].join("-");

        dateInput.min = localDate;
    }

    // Homepage flight search form.
    const searchForm = document.getElementById("flightSearchForm");

    if (searchForm) {
        const tripType = document.getElementById("trip-type");
        const returnField = document.getElementById("return-date-field");
        const returnDate = document.getElementById("return-date");
        const departureDate = document.getElementById("travel-date");

        function updateReturnDateVisibility() {
            const isRoundTrip = tripType.value === "round_trip";
            returnField.hidden = !isRoundTrip;
            returnDate.disabled = !isRoundTrip;
            returnDate.required = isRoundTrip;

            if (isRoundTrip) {
                returnDate.min = departureDate.value || localDateToday();
            }
        }

        tripType.addEventListener("change", updateReturnDateVisibility);

        departureDate.addEventListener("change", function () {
            returnDate.min = departureDate.value || localDateToday();

            if (returnDate.value && returnDate.value <= departureDate.value) {
                returnDate.value = "";
            }
        });

        updateReturnDateVisibility();

        searchForm.addEventListener("submit", function (event) {
            event.preventDefault();

            const departure = document.getElementById("departure").value.trim();
            const arrival = document.getElementById("arrival").value.trim();
            const date = departureDate.value;
            const selectedTripType = tripType.value;
            const returnValue = returnDate.value;
            const message = document.getElementById("search-message");

            message.textContent = "";

            if (!departure || !arrival || !date) {
                message.textContent = "Please complete all flight search fields.";
                return;
            }

            if (departure.toLowerCase() === arrival.toLowerCase()) {
                message.textContent = "Departure and destination must be different.";
                return;
            }

            if (date < localDateToday()) {
                message.textContent = "Please select today or a future date.";
                return;
            }

            if (selectedTripType === "round_trip") {
                if (!returnValue) {
                    message.textContent = "Please select a return date.";
                    return;
                }

                if (returnValue <= date) {
                    message.textContent =
                        "The return date must be after the departure date.";
                    return;
                }
            }

            const searchParams = new URLSearchParams({
                departure: departure,
                arrival: arrival,
                travel_date: date,
                trip_type: selectedTripType
            });

            if (selectedTripType === "round_trip") {
                searchParams.set("return_date", returnValue);
            }

            window.location.href =
                "/flights/search?" + searchParams.toString();
        });
    }
});


function localDateToday() {
    const today = new Date();

    return [
        today.getFullYear(),
        String(today.getMonth() + 1).padStart(2, "0"),
        String(today.getDate()).padStart(2, "0")
    ].join("-");
}
