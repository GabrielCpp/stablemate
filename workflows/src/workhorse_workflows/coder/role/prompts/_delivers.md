{% if delivers %}
A manual or a design page says where the product is going, and the book says what the app does today.
This story makes the pages true at these places, and only there:

{% for place in delivers %}- `{{ place }}`
{% endfor %}
{% else %}
A manual or a design page says where the product is going, and the book says what the app does today.
This story delivers no place of a page.
{% endif %}
{% if planned_elsewhere %}
Other open stories deliver these places of the same pages:

{% for place in planned_elsewhere %}- {{ place }}
{% endfor %}
{% endif %}
