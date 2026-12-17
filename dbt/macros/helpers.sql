{% macro safe_divide(numerator, denominator) -%}
    ({{ numerator }}) / nullif(({{ denominator }}), 0)
{%- endmacro %}

{% macro flag(condition) -%}
    case when {{ condition }} then 1 else 0 end
{%- endmacro %}
