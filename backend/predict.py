
    st.write("")

    months = predict_backend.MONTHS
    nasa_monthly, nasa_source = predict_backend.predict_nasa_previous_year_monthly(
        latitude=roof["latitude"],
        longitude=roof["longitude"],
        capacity_kw=capacity_kw,
        panel_type=roof["panel_type"],
        system_type=system_type,
    )
    generation = [nasa_monthly[m] for m in months]

    section_heading(
        "Monthly solar production",
        f"Expected generation for each month based on {nasa_source}.",
    )

    with st.container(border=True):

        monthly_chart = go.Figure()

        monthly_chart.add_trace(
            go.Bar(
                x=[m[:3] for m in months],
                y=generation,
                name="Solar generation (kWh)",
                marker_color="#15966A",
                marker_line_width=0,
            )
        )

        monthly_chart.update_layout(
            title=f"Monthly solar generation ({nasa_source})",
            yaxis_title="Energy (kWh)",
            yaxis=dict(rangemode="tozero", zeroline=True),
            legend=dict(orientation="h", y=-0.15),
        )

        style_figure(monthly_chart, 400)

        st.plotly_chart(monthly_chart, **PLOT_FULL)
